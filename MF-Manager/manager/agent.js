'use strict';
const mfModules = new Map();
let mfNext = 0;
const emit = send;
const physical = createSharedHookBroker(Interceptor, error => emit({mf:'broker-fault',error:String(error)}));

function releaseModule(id) {
    const item = mfModules.get(id);
    if (!item) return true;
    item.stopping = true;
    let safe = true;
    for (const owner of item.owners) if (!physical.drainOwner(owner)) safe = false;
    if (!safe) return false;
    for (const [handle,cancel] of item.timers) cancel(handle);
    item.timers.clear();
    mfModules.delete(id);
    return true;
}

rpc.exports = {
    loadmodule(id, source) {
        if (mfModules.has(id)) throw Error('Module already loaded: '+id);
        const item = {exports:{},owners:new Set(),timers:new Map(),stopping:false};
        mfModules.set(id,item);
        const prefix='m'+(++mfNext)+'.';
        const owner = key => {
            if (typeof key !== 'string' || !/^[a-z0-9_.-]{1,48}$/.test(key)) throw Error('Invalid hook owner');
            return prefix+key;
        };
        const broker = Object.freeze({
            acquire(key,target,kind,callbacks) {
                if (item.stopping) throw Error('Module is stopping');
                const name=owner(key);
                item.owners.add(name);
                return physical.acquire(name,target,kind,callbacks);
            },
            release:(key,target)=>physical.release(owner(key),target),
            releaseOwner:key=>physical.releaseOwner(owner(key)),
            drainLease:(key,target)=>physical.drainLease(owner(key),target),
            drainOwner:key=>physical.drainOwner(owner(key)),
            originalCode:(target,size)=>physical.originalCode(target,size),
            status:()=>physical.status(),
        });
        const publish = (payload,data) => emit({mf:'event',module:id,payload},data);
        const timeouts = (callback,delay,...args) => {
            const handle=setTimeout(() => {
                item.timers.delete(handle);
                callback(...args);
            },delay);
            item.timers.set(handle,clearTimeout);
            return handle;
        };
        const intervals = (callback,delay,...args) => {
            const handle=setInterval(callback,delay,...args);
            item.timers.set(handle,clearInterval);
            return handle;
        };
        const cancel = handle => {
            const stop=item.timers.get(handle);
            if (stop) stop(handle);
            item.timers.delete(handle);
        };
        const shared = Object.freeze({flush:()=>Interceptor.flush()});
        try {
            const local={exports:item.exports};
            new Function('rpc','send','createSharedHookBroker','Interceptor','setTimeout','setInterval',
                'clearTimeout','clearInterval','setImmediate','clearImmediate',
                source)(local,publish,()=>broker,shared,timeouts,intervals,cancel,cancel,
                        (callback,...args)=>timeouts(callback,0,...args),cancel);
            item.exports=local.exports;
        } catch(error) {
            if(!releaseModule(id)) emit({mf:'module-fault',module:id,error:'LOAD_CLEANUP_PENDING'});
            throw error;
        }
        return true;
    },
    callmodule(id,method,args) {
        const item=mfModules.get(id);
        if(!item || !Object.prototype.hasOwnProperty.call(item.exports,method) ||
          typeof item.exports[method]!=='function') throw Error('Unknown module method: '+id+'/'+method);
        return item.exports[method](...args);
    },
    releasemodule: releaseModule,
    status() { return {modules:[...mfModules.keys()],broker:physical.status()}; },
    close() {
        if(mfModules.size) throw Error('Modules still own resources');
        return physical.quiesce();
    },
};

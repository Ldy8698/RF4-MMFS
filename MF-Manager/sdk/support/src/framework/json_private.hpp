#pragma once
#include <cstdint>
#include <string>
#include <string_view>
namespace rf4::mod::v1::json_private {
inline bool utf8_valid(std::string_view s) noexcept {
    for (std::size_t i=0; i<s.size();) {
        const auto b=static_cast<unsigned char>(s[i]);
        if (b < 0x80) { if (b == 0) return false; ++i; continue; }
        unsigned n=0; std::uint32_t cp=0;
        if (b >= 0xC2 && b <= 0xDF) { n=2; cp=b & 0x1F; }
        else if (b >= 0xE0 && b <= 0xEF) { n=3; cp=b & 0x0F; }
        else if (b >= 0xF0 && b <= 0xF4) { n=4; cp=b & 0x07; }
        else return false;
        if (i+n>s.size()) return false;
        for (unsigned k=1;k<n;++k) {
            const auto c=static_cast<unsigned char>(s[i+k]);
            if ((c & 0xC0) != 0x80) return false;
            cp=(cp<<6)|(c & 0x3F);
        }
        if ((n==2 && cp<0x80)||(n==3 && cp<0x800)||(n==4 && cp<0x10000)||
            cp>0x10FFFF||(cp>=0xD800&&cp<=0xDFFF)) return false;
        i+=n;
    }
    return true;
}
inline void escaped(std::string& out, std::string_view s) {
    constexpr char hex[]="0123456789abcdef";
    out+='"';
    for (unsigned char c : s) {
        switch (c) {
        case '"': out+="\\\""; break;
        case '\\': out+="\\\\"; break;
        case '\b': out+="\\b"; break;
        case '\f': out+="\\f"; break;
        case '\n': out+="\\n"; break;
        case '\r': out+="\\r"; break;
        case '\t': out+="\\t"; break;
        default:
            if (c<32) { out+="\\u00"; out+=hex[c>>4]; out+=hex[c&15]; }
            else out+=static_cast<char>(c);
        }
    }
    out+='"';
}
} // namespace rf4::mod::v1::json_private

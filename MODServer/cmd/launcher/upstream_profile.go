package main

import (
	"crypto/rand"
	"crypto/tls"
	"errors"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"

	"gopkg.in/yaml.v3"
	"rf4server/internal/config"
)

func upstreamProfile(source, dest, steamGame, panel string) error {
	// Inherited overrides must not redirect the isolated services.
	for _, entry := range os.Environ() {
		for i := range entry {
			if entry[i] == '=' {
				if i >= 4 && strings.EqualFold(entry[:4], "RF4_") {
					_ = os.Unsetenv(entry[:i])
				}
				break
			}
		}
	}
	original, err := config.Load(source)
	if err != nil {
		return err
	}
	cfg, err := config.Load("")
	if err != nil {
		return err
	}
	cfg.Launcher = original.Launcher
	cfg.Launcher.HostsSwitch = false
	if cfg.Launcher.GamePath == "" {
		cfg.Launcher.GamePath = steamGame
	}
	if cfg.Launcher.GamePath != "" {
		if _, err := buildGameCommand(cfg.Launcher.GamePath, cfg.Launcher.GameRegion); err != nil {
			return err
		}
	}
	cfg.Gateway = original.Gateway
	cfg.Game = original.Game
	cfg.Admin.HTTPAddr, cfg.Admin.ObsAddr = original.Admin.HTTPAddr, original.Admin.ObsAddr
	cfg.Gateway.CertFile = original.Gateway.CertFile
	cfg.Gateway.KeyFile = original.Gateway.KeyFile
	if !filepath.IsAbs(cfg.Gateway.CertFile) {
		cfg.Gateway.CertFile = filepath.Join(filepath.Dir(source), cfg.Gateway.CertFile)
	}
	if !filepath.IsAbs(cfg.Gateway.KeyFile) {
		cfg.Gateway.KeyFile = filepath.Join(filepath.Dir(source), cfg.Gateway.KeyFile)
	}
	cfg.Gateway.RequireExistingTLS = true
	if _, err := tls.LoadX509KeyPair(cfg.Gateway.CertFile, cfg.Gateway.KeyFile); err != nil {
		return fmt.Errorf("original TLS files could not be loaded: %w", err)
	}
	cfg.SQLite.Path = "data/modserver.sqlite3"
	cfg.SQLite.StaticPath = "../server/server_data/static.sqlite3"
	cfg.Game.FrictionMod = config.FrictionMod{Enabled: true, Feedback: true, MainDriveEnabled: true, LockEnabled: true}
	cfg.Admin.Password, cfg.Admin.JWTSecret = rand.Text(), rand.Text()
	cfg.Game.Tunnel.PSK = rand.Text()
	cfg.Gateway.Tunnel.PSK = cfg.Game.Tunnel.PSK
	if previous, err := config.Load(dest); err == nil {
		cfg.Admin.Password, cfg.Admin.JWTSecret = previous.Admin.Password, previous.Admin.JWTSecret
		cfg.Game.Tunnel.PSK = previous.Game.Tunnel.PSK
		cfg.Gateway.Tunnel.PSK = cfg.Game.Tunnel.PSK
		if previous.Launcher.GamePath != "" {
			if _, err := buildGameCommand(previous.Launcher.GamePath, previous.Launcher.GameRegion); err != nil {
				return err
			}
			cfg.Launcher = previous.Launcher
			cfg.Launcher.HostsSwitch = false
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return err
	}
	if cfg.Gateway.Tunnel.Addr != cfg.Game.Tunnel.Addr {
		return fmt.Errorf("configured tunnel endpoints differ")
	}
	route, err := net.ResolveIPAddr("ip4", cfg.Gateway.LoginDomain)
	if err != nil || !route.IP.IsLoopback() {
		return fmt.Errorf("existing login domain does not resolve to loopback")
	}
	addresses := []string{panel, cfg.Gateway.LoginAddr, cfg.Gateway.LoginCompatAddr, cfg.Gateway.RealtimeAddr, cfg.Gateway.ObsAddr, cfg.Game.Tunnel.Addr, cfg.Game.ObsAddr}
	if port := os.Getenv("LOCAL_FATIGUE_PORT"); port != "" {
		addresses = append(addresses, net.JoinHostPort("127.0.0.1", port))
	}
	var listeners []net.Listener
	defer func() {
		for _, listener := range listeners {
			_ = listener.Close()
		}
	}()
	for _, addr := range addresses {
		if addr == "" {
			continue
		}
		host, port, err := net.SplitHostPort(addr)
		number, e := strconv.Atoi(port)
		if err != nil || e != nil || host != "127.0.0.1" || number < 1 {
			return fmt.Errorf("expected explicit loopback endpoint: %s", addr)
		}
		listener, err := net.Listen("tcp4", addr)
		if err != nil {
			return fmt.Errorf("port %s is unavailable; stop the other launcher first: %w", addr, err)
		}
		listeners = append(listeners, listener)
	}
	data, err := yaml.Marshal(cfg)
	if err != nil {
		return err
	}
	temporary := dest + ".tmp"
	if err := os.WriteFile(temporary, data, 0600); err != nil {
		return err
	}
	return os.Rename(temporary, dest)
}

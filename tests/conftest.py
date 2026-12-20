"""Hermetic test defaults: no user model credentials or external sockets."""
import ipaddress
import socket

import pytest


@pytest.fixture(autouse=True)
def isolated_model_runtime(tmp_path_factory, monkeypatch):
    from cueglide.hud import models

    runtime = tmp_path_factory.mktemp('isolated-model-runtime')
    home = runtime / 'model-runtime'
    home.mkdir()
    monkeypatch.setenv('LOCALAPPDATA', str(runtime / 'local-app-data'))
    monkeypatch.delenv('DOKKAEBI_GEMINI_KEY', raising=False)
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    monkeypatch.setattr(models, '_home', lambda: home)
    monkeypatch.setattr(models, '_gemini_key', lambda: '')
    for name in ('_catalog_cache', '_registry_cache', '_catalog_credentials', '_http_pool'):
        monkeypatch.setattr(models, name, {})

    blocked = []
    def check(address):
        host = address[0]
        try:
            allowed = host == 'localhost' or ipaddress.ip_address(host).is_loopback
        except ValueError:
            allowed = False
        if not allowed:
            blocked.append(True)
            pytest.fail('External socket blocked by test isolation', pytrace=True)

    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex
    create_connection = socket.create_connection

    def guarded_connect(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6): check(address)
        return connect(sock, address)

    def guarded_connect_ex(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6): check(address)
        return connect_ex(sock, address)

    def guarded_create_connection(address, *args, **kwargs):
        check(address)
        return create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, 'connect', guarded_connect)
    monkeypatch.setattr(socket.socket, 'connect_ex', guarded_connect_ex)
    monkeypatch.setattr(socket, 'create_connection', guarded_create_connection)
    yield
    for idle in models._http_pool.values():
        for connection in idle:
            connection.close()
    if blocked:
        pytest.fail('External socket attempt detected (including background workers)')

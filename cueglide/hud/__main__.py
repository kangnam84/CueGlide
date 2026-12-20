import argparse
import runpy


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--no-window', action='store_true')
    parser.add_argument('--legacy', action='store_true')
    args = parser.parse_args()
    if args.legacy:
        runpy.run_module('cueglide', run_name='__main__')
        return
    from .server import HUDServer
    from .app import launch
    server = HUDServer(args.port)
    try:
        if args.no_window:
            print(server.url, flush=True)  # local stdout only, for test drivers
        else:
            launch(server)
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()

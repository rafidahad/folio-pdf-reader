"""Start Folio without a console window, from a source checkout or a frozen build."""
import multiprocessing
import os
import runpy
import sys

if not getattr(sys, 'frozen', False):  # a frozen build already carries the package
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == '__main__':
    # A spawned OCR worker re-enters here and must not open a second window.
    multiprocessing.freeze_support()
    for name in ('stdout', 'stderr'):  # pythonw and windowed builds have no console
        if getattr(sys, name, None) is None:
            setattr(sys, name, open(os.devnull, 'w', encoding='utf-8'))
    from folio.runtime import WORKER_FLAG
    if len(sys.argv) > 2 and sys.argv[1] == WORKER_FLAG:
        runpy.run_module('folio.' + sys.argv[2], run_name='__main__', alter_sys=True)
    elif sys.argv[1:] in (['--register'], ['--unregister']):
        from folio.register import main
        main(['--uninstall'] if sys.argv[1] == '--unregister' else [])
    else:
        from folio.__main__ import main
        sys.exit(main())

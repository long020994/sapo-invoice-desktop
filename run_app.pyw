import sys

if '--backup-catalog' in sys.argv:
    from catalog_backup import run_startup_backup
    run_startup_backup()
else:
    from app import main
    main()

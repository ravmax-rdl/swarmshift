from swarmshift.cli import main

# Guarded: a spawned worker (Windows) imports this module again, and must not rerun the command.
if __name__ == "__main__":
    raise SystemExit(main())

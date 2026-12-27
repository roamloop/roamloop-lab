"""Source tree entry point named by openenv.yaml."""
from roamloop_lab_env.app import app, main as serve


def main():
    serve()


if __name__ == "__main__":
    main()

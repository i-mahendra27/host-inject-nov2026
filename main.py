"""Host Inject GUI - Entry Point."""
import sys
import os
from pathlib import Path

# Ensure paths module is importable
sys.path.insert(0, str(Path(__file__).parent))

from utils.paths import ensure_dirs


def main():
    """Run GUI or elevated process."""
    # Create required directories on startup
    ensure_dirs()

    from gui.main_window import main as gui_main
    gui_main()


if __name__ == "__main__":
    # Handle elevated process mode (exit codes: EXIT_* in core/hosts_writer.py)
    if len(sys.argv) >= 3 and sys.argv[1] == "--apply":
        queue_path = sys.argv[2]
        if os.path.exists(queue_path):
            import json
            try:
                with open(queue_path, 'r', encoding='utf-8') as f:
                    queue = json.load(f)

                from core.hosts_writer import write_hosts_from_queue, EXIT_SUCCESS
                exit_code = write_hosts_from_queue(queue, queue_path)
                sys.exit(exit_code)
            except Exception:
                try:
                    os.unlink(queue_path)
                except Exception:
                    pass
                sys.exit(2)
        else:
            sys.exit(2)
    elif len(sys.argv) >= 3 and sys.argv[1] in ("--restore", "--undo"):
        restore_path = sys.argv[2]
        if os.path.exists(restore_path):
            try:
                from core.hosts_writer import restore_hosts_from_file
                exit_code = restore_hosts_from_file(restore_path, undo=sys.argv[1] == "--undo")
                sys.exit(exit_code)
            except Exception:
                try:
                    os.unlink(restore_path)
                except Exception:
                    pass
                sys.exit(2)
        else:
            sys.exit(2)
    else:
        main()

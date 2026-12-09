from __future__ import annotations

import logging

from kerlyx.ui.app import KerlyxWindow


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    app = KerlyxWindow()
    app.mainloop()


if __name__ == "__main__":
    main()
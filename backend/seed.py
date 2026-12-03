"""Reset the UnderCover database from the files in data/."""

from backend import db


def main() -> None:
    """Print what the reset loaded."""
    counts = db.reset()
    print(
        f"Seeded {counts['claims']} claims, {counts['policies']} policies, "
        f"{counts['customers']} customers and {counts['handlers']} handlers."
    )


if __name__ == "__main__":
    main()

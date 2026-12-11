"""Pull every raw source into data/raw/. Safe to re-run: finished past files are skipped."""
from . import elexon, neso, weather


def main() -> None:
    for name, mod in [("NESO", neso), ("Elexon", elexon), ("Open-Meteo", weather)]:
        print(f"pulling {name} ...", flush=True)
        mod.pull()
    print("done")


if __name__ == "__main__":
    main()

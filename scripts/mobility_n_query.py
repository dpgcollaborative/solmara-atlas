"""Query one direction of travel in a sealed Solmara M2 settlement."""

import argparse
import json
from pathlib import Path

import mobility_n_data as api
from mobility_profiles import PROFILES, WEATHER
from mobility_query import feature, read_rules, route


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("place_id")
    cli.add_argument("door_id")
    cli.add_argument("--profile", choices=PROFILES, default="chair")
    cli.add_argument("--weather", choices=WEATHER, default="dry")
    goal = cli.add_mutually_exclusive_group()
    goal.add_argument(
        "--target", type=int, choices=(0, 1), default=0, help="Local target (default 0)"
    )
    goal.add_argument(
        "--stop", action="store_true", help="Use the G2 settlement stop for comparison"
    )
    cli.add_argument("--proposal", action="store_true", help="Apply the local proposal")
    cli.add_argument(
        "--return-trip",
        action="store_true",
        help="Travel from the target to the door only",
    )
    cli.add_argument(
        "--geojson", action="store_true", help="Write an EPSG:4326 GeoJSON feature"
    )
    args = cli.parse_args(argv)
    folder = args.folder.resolve()
    try:
        api.verify(folder)
        if args.place_id not in api.catalogue(folder):
            raise ValueError(f"Unknown place {args.place_id}")
        data = api.load(folder, args.place_id)
        if args.stop:
            # A pilot's two local targets can both differ from its benchmark.
            data["targets"] = [[data["stop"], data["name"] + " · settlement stop"]]
        result = route(
            data,
            read_rules(folder),
            args.door_id,
            profile=args.profile,
            weather=args.weather,
            target=args.target,
            proposal=args.proposal,
            return_trip=args.return_trip,
        )
        if args.stop:
            result["target"] = "stop"
        if args.geojson:
            result = feature(data, result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Audit the LA real-car fleet mix (T-019).

    python3 tools/fleet_mix.py            # category shares from cars.json weights
    python3 tools/fleet_mix.py --sim 200000

Weights in assets/lib/cars/cars.json are what real_cars.maybe_pick() actually
draws with, so uniform weights mean a Lamborghini is as likely as a Corolla.
TARGET is the LA street mix this repo is aiming at; exit 1 if a model is
uncategorised or a category is more than 3 points off target.
"""
import json, os, sys, random, collections

HERE = os.path.dirname(os.path.abspath(__file__))
CARS = os.path.join(HERE, "..", "assets", "lib", "cars", "cars.json")
TARGET = {'economy': (42.0, 'ford-focus ford-fusion honda-civic honda-fit kia-soul nissan-sentra nissan-versa toyota-camry toyota-corolla toyota-prius toyota-yaris'), 'suv': (26.0, 'chevrolet-blazer chevrolet-equinox chevrolet-suburban chevrolet-trailblazer cadillac-escalade dodge-durango ford-bronco ford-edge honda-cr-v hyundai-santa-fe hyundai-tucson jeep-cherokee jeep-compass jeep-grand-cherokee jeep-renegade jeep-wrangler kia-sportage land-rover-defender-90 subaru-forester subaru-outback toyota-corolla-cross volkswagen-tiguan volvo-xc60 audi-q7 audi-q8 porsche-cayenne mercedes-benz-mersedes-gls'), 'truck_van': (12.0, 'chevrolet-silverado chevrolet-express dodge-ram ford-ranger nissan-frontier toyota-hilux tesla-cybertruck mercedes-benz-sprinter van-entrega generico-caminhao'), 'premium': (11.0, 'audi-a4 audi-a5 audi-a6 audi-e-tron audi-tt bmw_m2 bmw_m3 bmw_m4 mercedes-benz-c180 mercedes-benz-cls lexus-es porsche-panamera porsche-taycan volvo-v60 land-rover-range-rover land-rover-range-rover-sport land-rover-range-rover-velar'), 'sports': (7.0, 'chevrolet-camaro chevrolet-corvette-c8 dodge-challenger-srt dodge-charger ford-mustang nissan-gt-r subaru-impreza toyota-86 toyota-supra-mk4 porsche-718 porsche-911 honda-nsx vw-kombi'), 'exotic': (1.5, 'ferrari_458 ferrari_cilindri ferrari_f40 ferrari_f430 ferrari_f488 ferrari_f812 ferrari_roma-2020 ferrari_sf90 lamborghini_aventador lamborghini_estoque-2008 lamborghini_huracan lamborghini_lanzador-2023 lamborghini_revuelto lamborghini_temerario lamborghini_urus-2019 mclaren_570s-2016 mclaren_artura-2023 mclaren_elva-2021 mclaren_f1lm mclaren_gt-2020 bugatti-bolide bugatti-chiron bugatti-tourbillon audi-r8 dodge-viper porsche-911-gt3'), 'police': (0.5, 'dodge-charger-police'), 'concept': (0.0, 'car_concept')}
STEM2CAT = {s: c for c, (_p, l) in TARGET.items() for s in l.split()}


def shares(weights):
    tot = sum(weights.values()) or 1.0
    out = collections.Counter()
    for k, w in weights.items():
        out[STEM2CAT.get(k[:-4], "UNCATEGORISED")] += 100.0 * w / tot
    return out


def main():
    cj = json.load(open(CARS))
    weights = {k: float(v.get("weight", 1.0)) for k, v in cj.items()}
    unknown = sorted(k for k in cj if k[:-4] not in STEM2CAT)
    got = shares(weights)
    print("models: %d" % len(cj))
    print("%-14s %6s %8s %8s" % ("category", "models", "share%", "target%"))
    n = collections.Counter(STEM2CAT.get(k[:-4], "?") for k in cj)
    bad = []
    for c, (pct, _l) in TARGET.items():
        print("%-14s %6d %8.2f %8.2f" % (c, n[c], got[c], pct))
        if abs(got[c] - pct) > 3.0:
            bad.append(c)
    if "--sim" in sys.argv:
        R = random.Random(7)
        ks = list(weights)
        hits = collections.Counter(R.choices(ks, weights=[weights[k] for k in ks],
                                             k=int(sys.argv[sys.argv.index("--sim") + 1])))
        sim = collections.Counter()
        for k, c in hits.items():
            sim[STEM2CAT.get(k[:-4], "?")] += 100.0 * c / sum(hits.values())
        print("simulated picks:", {k: round(v, 2) for k, v in sim.items()})
    if unknown:
        print("UNCATEGORISED:", unknown)
    if bad:
        print("OFF TARGET (>3 points):", bad)
    return 1 if (unknown or bad) else 0


if __name__ == "__main__":
    sys.exit(main())

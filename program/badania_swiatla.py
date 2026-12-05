"""Porównanie odpowiedzi na światło tablicy w tych samych warunkach nocnych."""

import argparse
from copy import deepcopy
import json
from math import hypot, pi

from akwarium import DEMO_START, STEP
from badania_pamieci import advance, isolate, pose, SEEDS
from ecosystem import SIGN_LOOKOUT, novelty
from model import Aquarium


RADIUS = 70
LIMIT = 4.5
# Two mirror positions and three tangential/opposing starting orientations per position.
STARTS = [(sx * RADIUS, -12, bearing + offset)
          for sx, bearing in ((-1, 0), (1, pi)) for offset in (-pi / 2, pi / 2, pi)]


def night_tank(seed, founder):
    world = isolate(seed, founder)
    world.data['clock'] = DEMO_START + 6 * 3600
    world.data['last_auto'] = world.local_time().date().isoformat()
    return world


def familiarise(world):
    # Three actual crossings of the observation area on independent passes.
    x, y = SIGN_LOOKOUT
    for i in range(3):
        fish = pose(world, x + 87, y - 8, pi)
        fish['energy'] = 0.85
        advance(world)
        pose(world, x - 26, y, 0)['energy'] = 0.85
        for _ in range(8):
            advance(world)
            if fish.get('sign_memory', {}).get('visits', 0) == i + 1:
                break
        assert fish['sign_memory']['visits'] == i + 1


def probe(sample, state, offsets):
    world = Aquarium('live', 0, DEMO_START, saved=deepcopy(sample.data), sign_light=state != 'ciemna')
    fish = world.fish[0]
    if state in ('ciemna', 'nowa'):
        fish.pop('sign_memory', None)
    if state == 'po_przerwie':
        # The report uses the model's decay equation after 72 h away, at the same night hour.
        world.data['hours'] += 72.0
        world.data['clock'] += 72 * 3600
        world.data['last_auto'] = world.local_time().date().isoformat()
    dx, dy, heading = offsets
    x, y = SIGN_LOOKOUT
    pose(world, x + dx, y + dy, heading)['energy'] = .85
    response = novelty(fish, world.data['hours'])
    minimum = hypot(dx, dy)
    for _ in range(round(LIMIT / STEP)):
        advance(world)
        minimum = min(minimum, hypot(fish['x'] - x, fish['y'] - y))
        if minimum < 24:
            break
    return int(minimum < 24), minimum, response


def competing_cues(sample, condition):
    world = Aquarium('live', 0, DEMO_START, saved=deepcopy(sample.data))
    x, y = SIGN_LOOKOUT
    fish = pose(world, x + 55, y - 12, 0.0)
    fish.pop('sign_memory', None)
    fish['energy'] = .25 if condition == 'pokarm' else .88
    if condition == 'pokarm':
        world.data['food'] = [{'x': x + 79, 'y': y - 12, 'until': 99}]
    shark = dict(fish, x=fish['x'] - 25) if condition == 'rekin' else None
    for _ in range(15):
        world._think(fish, [fish], shark)
    return ('swiatlo' if fish['watching_sign'] else
            ('eksploracja', 'pokarm', 'lawica', 'ucieczka')[fish['action']])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ziarna', type=int, nargs='+', default=SEEDS)
    args = parser.parse_args()
    rows = {key: [] for key in ('ciemna', 'nowa', 'po_3_wizytach', 'po_przerwie')}
    competition = {key: {} for key in ('spokoj', 'pokarm', 'rekin')}
    for seed in args.ziarna:
        for founder in range(3):
            tank = night_tank(seed, founder)
            familiarise(tank)
            for state, group in rows.items():
                group.extend(probe(tank, state, offsets) for offsets in STARTS)
            for condition, counts in competition.items():
                choice = competing_cues(tank, condition)
                counts[choice] = counts.get(choice, 0) + 1
    summary = {}
    for state, group in rows.items():
        n = len(group)
        summary[state] = {'proby': n, 'doplynely': sum(r[0] for r in group),
                          'srednia_min_odleglosc': round(sum(r[1] for r in group) / n, 2),
                          'nowosc_na_starcie': round(sum(r[2] for r in group) / n, 3)}
    print(json.dumps({'ziarna': args.ziarna, 'cel': SIGN_LOOKOUT, 'limit_s': LIMIT,
                      'procedura': 'Trzy syte ryby rezydentne, dwa lustrzane punkty startowe, trzy orientacje. '
                      'Każda próba zaczyna się 71 jednostek od tablicy. Warunki porównujemy na kopiach tych samych sieci. '
                      'Mierzymy rzeczywiste wejście w promień 24 jednostek również przy zgaszonej tablicy. '
                      'Wygaszanie po trzech fizycznych wejściach. Odzyskanie zainteresowania po upływie 72 godzin modelu '
                      'bez dalszych kontaktów. Próby powtórzone na tej samej rybie są powiązane.',
                      'podsumowanie': summary, 'wybor_ruchu_przy_stalych_bodzcach': competition,
                      'proba_bodzcow': 'Osobno mierzymy decyzję po 15 ocenach sieci bez ruchu. Pokarm podajemy '
                      'głodnej rybie, rekina pokazujemy sytej rybie blisko nowej tablicy.'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

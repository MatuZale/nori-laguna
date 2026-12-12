# Nori Laguna

**English** · [Polski](README.pl.md)

**An artificial-life aquarium for Raspberry Pi 4.** Fish learn to forage, inherit body shapes and neural networks, and compete for food in a lagoon shaped by weather and seasons.

[Run the demo](#quick-start) · [Install on Raspberry Pi](#raspberry-pi) · [Watch on your phone](docs/viewer.md) · [Releases](https://github.com/MatuZale/nori-laguna/releases)

![Nori's browser panel at night with living fish, the castle, seasonal readings and a fish profile](docs/nori-lagoon.png)

## Quick start

On macOS or Linux, use Python 3.10+ and system time zone data. The browser demo uses only the Python standard library.

```sh
git clone https://github.com/MatuZale/nori-laguna.git
cd nori-laguna
python3 program/akwarium.py --weather-demo
```

Open the [aquarium panel](http://127.0.0.1:8765/), [two-tank lab](http://127.0.0.1:8765/lab) or [HDMI layout](http://127.0.0.1:8765/hdmi). Each day in the demo takes 22 seconds. The browser starts in English and remembers your **EN / PL** choice. Use `?lang=pl` or `?lang=en` to choose a language in a shared link.

The current model is available on `main`. The [0.2.1 preview](https://github.com/MatuZale/nori-laguna/releases/tag/v0.2.1) and [0.1.0 release](https://github.com/MatuZale/nori-laguna/releases/tag/v0.1.0) represent earlier versions.

## A living lagoon

Light replenishes food in **four plant beds and five drifting plankton colonies**. Fish share these limited reserves. Plants also shelter fish from turbulence, and simulated water temperature changes how much energy they spend. Seasons follow the calendar in live mode and last five simulated days each in the accelerated demo.

In **Aquarium settings → Ecosystem**, choose steady, scarce, abundant or seasonal automatic feeding. Manual feeding still uses the number of fish present. The tank holds at most 128 pellets. New weather aquariums start with **Living lagoon** enabled. When updating an existing aquarium, turn it on in settings and save to keep the same fish in the new habitat.

In Tricity mode, observations from Gdańsk-Rębiechowo (EPGD) drive rain, snow and wind at the surface. Simulated weather takes over when observations are more than two hours old or unavailable. The weather station supplies outdoor conditions. The model calculates the lagoon's water temperature.

## Watch a fish grow up

Each fish in weather mode has a recurrent neural network with **64 neurons and 600 weighted connections**. Food and calmer water can reward a fish's decisions and change its weights during its life. Offspring inherit body traits and network weights from both parents. Mutations can change a trait, a weight or the wiring of a connection.

Select a fish to see its diet, time at each depth, time alongside other fish and the cells it has visited in a 12 × 6 grid. After 24 observed aquarium hours, the inspector shows a behaviour label derived from the measurements. **View family** compares inherited markings, fins and temperament with daily behaviour. **First day** follows the young fish and both parents during the same 24-hour window. It measures the choice to shoal separately from visible fish swimming close to each other in similar directions.

![First-day family comparison with a young fish and both parents](docs/nori-family.png)

Fish can rest at the castle, dart when startled and grow accustomed to Matuzale's visits. [Watch Nori, Figa and Mango in motion](docs/nori-ryby-w-ruchu.gif).

## Run a paired experiment

![Two aquariums with different rations and five days of mean energy readings](docs/nori-lab.png)

In **Lab**, start both tanks from the same seed or a copy of the running weather aquarium. Set each tank's weather, ration and habitat. The experiment runs in a separate process with simulated weather and steady rations. You can compare one copied population or 1, 5 or 10 consecutive seeds, for up to 365 paired days in total.

Replay the latest completed day for the first seed, compare daily measurements and download the raw CSV. A multi-seed run also estimates an exploratory 95% interval for the latest day's difference, using 2,000 resamples of the original pairs. Download the result before restarting Nori or running another experiment.

In a five-seed run with automatic weather and both habitats enabled, mean energy after day one was **78%** at 1.8 pellets per target fish and **60%** at 0.5. The CSV records each pair. [Five seeds, one day](docs/nori-lab-947-951.csv) · [One seed, five days](docs/nori-lab-947.csv) · [Earlier storm-learning study](docs/wyniki-pogody-0.2.json).

## Raspberry Pi

Back up any existing aquarium. On Raspberry Pi OS, from the directory containing the installer, run

```sh
bash instaluj.sh --two-screens
```

Use `NORI_LANG=pl bash instaluj.sh --two-screens` for Polish on TFT and HDMI. The Waveshare 480 × 320 screen shows the lagoon. The HDMI dashboard shows weather, population and save status. The weather aquarium saves to SQLite every five minutes and after births, deaths and feeding. [Installation and display setup](START.txt) · [Wiring and classic mode](program/README.md).

Keep the control panel on loopback. For viewing from a phone, set up the optional read-only service. [Private viewer setup](docs/viewer.md).

## Tests and license

Run `python3 -B -m unittest discover -s program`. The suite covers saved populations, inheritance and profiles, resource depletion and recovery, feeding, paired runs, the HDMI launcher and viewer permissions. Check the physical displays on the Pi after installation.

Code is under the [MIT License](LICENSE). Artwork, preview media and Matuzale branding are outside the scope of the software license. [Waveshare and third-party notices](program/THIRD_PARTY_NOTICES.md).

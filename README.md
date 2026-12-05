# Nori Laguna

**An artificial-life aquarium for Raspberry Pi 4 and a 480 × 320 Waveshare TFT.**

Watch fish forage, form shoals and take shelter while sunlight moves across the lagoon. Open the browser panel to follow an individual fish, inspect its neural network and trace its ancestry.

[Download for Raspberry Pi](https://github.com/MatuZale/nori-laguna/releases/latest) · [Polska instrukcja](program/README.md)

![A day in Nori Laguna](docs/nori-laguna-cykl-dnia.gif)

## How the fish behave

Nori Laguna is a two-dimensional agent-based simulation. Each fish spends energy as it swims and replenishes it by feeding. A recurrent neural network combines hunger, food proximity, neighbouring fish and perceived danger with its previous activity to choose between exploring, foraging, schooling and fleeing. Feedback from approaching or eating food changes some connection weights during a fish's life. A separate spatial memory lets it revisit productive feeding sites. Offspring can inherit weights that changed during their parents' lives, while mutations can add neurons or connections. The inherited networks and the behaviour they produce can therefore change across generations.

In ten accelerated runs of 365 simulated days, every aquarium ended with 17–21 resident fish. Those populations reproduced from living pairs without drawing ordinary fish from a reserve. The [test results](docs/wyniki.json) include the population runs, the save check and the rendering checks.

## Run it

- **Raspberry Pi with a Waveshare display.** Extract the release ZIP into your home directory and follow [START.txt](START.txt). The installer loads the existing aquarium when run from the same user account.
- **Browser preview.** Run `python3 program/akwarium.py --demo` from this checkout and open [127.0.0.1:8765](http://127.0.0.1:8765/). A simulated day lasts 22 seconds. The demo uses a separate save.

In live mode, the aquarium follows the local clock and replaces a single SQLite snapshot every hour. Family records remain available alongside the snapshot.

## License

The source code is available under the [MIT License](LICENSE). Artwork, preview media and Matuzale branding are outside the scope of the software license. See the [third-party notices](program/THIRD_PARTY_NOTICES.md) for the Waveshare driver attribution and licence.

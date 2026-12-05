# Nori Laguna

A desk aquarium for Raspberry Pi 4 and a 480 × 320 Waveshare TFT. Each fish swims, spends energy and chooses actions through its own recurrent neural network. Offspring inherit traits and connection weights from both parents. Mutations can change a weight or add connections and neurons, while individual fish also learn during their lifetime.

![A day in Nori Laguna](docs/nori-laguna-cykl-dnia.gif)

The aquarium follows the local clock. Sun and moon move across the sky, small waves catch the light, and gulls sometimes draw fish toward the surface. Fish can shelter inside the castle or briefly swim beyond the sides of the display. The browser panel shows ancestry, mutations and individual behaviour.

## Run it

- **Raspberry Pi with a Waveshare display.** Download the ZIP from [Releases](https://github.com/MatuZale/nori-laguna/releases), extract it and follow [START.txt](START.txt). The installer restores the existing aquarium when run from the same user account.
- **Browser preview.** Run `python3 program/akwarium.py --demo` from this checkout and open [127.0.0.1:8765](http://127.0.0.1:8765/). A simulated day lasts 22 seconds. The demo uses a separate save.

## Model and persistence

The simulation runs in Python. TFT and browser renderers share the day palette and the light atlas. In live mode the aquarium overwrites one SQLite snapshot every hour. Family records remain available alongside the snapshot.

Ten accelerated trials of 365 simulated days ended with 17–21 resident fish. In those trials, offspring of the resident fish came from pairs in the aquarium. The [test results](docs/wyniki.json) include the population runs, the save check and visual tests. Read the [Polish guide](program/README.md) for wiring and model details.

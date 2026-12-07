# Nori Laguna

**A desk aquarium with fish that learn and evolve, built for Raspberry Pi 4.**

Fish forage, swim in shoals and take shelter in a stone castle. Their inherited body shapes affect how they turn and how much energy they spend swimming. The browser panel lets you follow one fish closely enough to see it turn or catch a pellet, then inspect its neural connections and family tree.

![Nori swimming, Figa turning and Mango catching a pellet](docs/nori-ryby-w-ruchu.gif)

[Raspberry Pi preview 0.2.1](https://github.com/MatuZale/nori-laguna/releases/tag/v0.2.1) · [Stable 0.1.0](https://github.com/MatuZale/nori-laguna/releases/tag/v0.1.0) · [Polska instrukcja](program/README.md)

## Weather over the lagoon

The Tricity mode reads weather observations from Gdańsk-Rębiechowo (EPGD). Rain ripples the surface, snow shows above it, and wind makes the water rougher. That changes how much energy it takes to swim near the surface. If a report is over two hours old or none is available, simulated weather fronts take over. The next fresh report brings back the outdoor conditions automatically.

## How the fish behave

Each fish in weather mode has a recurrent neural network with **64 neurons and 600 weighted connections**. It combines signals from food, nearby fish, water turbulence, effort and previous neural activity. Feeding and moving into calmer water can change the weights during a fish's life. Offspring inherit traits and weights from both parents, and mutations can change a weight or rewire a connection. Existing weather saves gain the extra connections on first launch while keeping their previous weights, memories and family history.

Fish can drift, rest at the castle, hang back beyond the edge of the scene or dart away when startled. Matuzale sometimes passes through the lagoon. After calm encounters, fish can learn to spend more time watching him. The moon lights the lagoon at night, when points of blue light drift through the water.

In the 0.2.0 weather study, fish spent 50.4% of a new storm in the lower third of the lagoon after training in storms, compared with 36.3% after training in calm water. The trial used matched starting conditions and carried only the learned weights into the new storm. [Weather study data](docs/wyniki-pogody-0.2.json).

## Run it

- **Raspberry Pi.** Extract `nori-laguna-trojmiasto.zip` and run `bash instaluj.sh --dwa-ekrany` on Raspberry Pi OS. The 480 × 320 Waveshare TFT shows the lagoon. The HDMI dashboard shows weather, population statistics and the last confirmed save. The weather population starts in its own SQLite database. It saves every five minutes and after births, deaths and feedings. [Installation and display details](START.txt).
- **Browser demo.** Run `python3 program/akwarium.py --weather-demo` from this checkout. Open the [aquarium panel](http://127.0.0.1:8765/) or the [HDMI layout](http://127.0.0.1:8765/hdmi). A simulated day lasts 22 seconds. Choose a storm, snow or outdoor weather from the panel.

On Raspberry Pi OS Desktop, the HDMI helper opens a maximized Chromium window with a temporary profile and software rendering. A manual launch with those rendering and profile settings restored the panel on a Pi 4 that showed a blank Chromium window. The automated launch with the new settings has a local regression test and still needs an on-device check.

## License

The source code is available under the [MIT License](LICENSE). Artwork, preview media and Matuzale branding are outside the scope of the software license. See the [third-party notices](program/THIRD_PARTY_NOTICES.md) for the Waveshare driver attribution and licence.

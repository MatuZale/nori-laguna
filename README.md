# Nori Laguna

**A desk aquarium with fish that learn and evolve, built for Raspberry Pi 4.**

Fish forage, swim in shoals and take shelter in a stone castle. Their inherited body shapes affect how they turn and how much energy they spend swimming. The browser panel lets you follow one fish closely enough to see it turn or catch a pellet, then inspect its neural connections and family tree.

![Nori swimming, Figa turning and Mango catching a pellet](docs/nori-ryby-w-ruchu.gif)

[Raspberry Pi preview 0.2.0](https://github.com/MatuZale/nori-laguna/releases/tag/v0.2.0) · [Stable 0.1.0](https://github.com/MatuZale/nori-laguna/releases/tag/v0.1.0) · [Polska instrukcja](program/README.md)

## Weather over the lagoon

The Tricity mode reads weather observations from Gdańsk-Rębiechowo (EPGD). Rain ripples the surface, snow shows above it, and wind makes the water rougher. That changes how much energy it takes to swim near the surface. If a report is over two hours old or none is available, simulated weather fronts take over. The next fresh report brings back the outdoor conditions automatically.

## How the fish behave

Each fish has a recurrent neural network that combines hunger, food, nearby fish and previous activity. In the weather mode it also senses the water, the castle, its own swimming effort and how easily it can turn. Curiosity, boldness and preference for shoaling vary between fish. Feedback from foraging or moving into calmer water changes some connection weights during a fish's life. Offspring inherit traits and connection weights from both parents. Mutations can change the body, the weights or the network's structure.

In eight paired trials on the same simulated fish, they spent 50.4% of a new storm in the lower third of the lagoon after training in storms, compared with 36.3% after training in calm water. The trial held the starting conditions and bodies fixed and carried only the learned weights into the new storm. [Weather study data](docs/wyniki-pogody-0.2.json).

## Run it

- **Raspberry Pi.** Extract `nori-laguna-trojmiasto.zip` and run `bash instaluj.sh --dwa-ekrany` on Raspberry Pi OS. The 480 × 320 Waveshare TFT shows the lagoon. The HDMI dashboard shows weather, population statistics and the last confirmed save. The weather population starts in its own SQLite database. It saves every five minutes and after births, deaths and feedings. [Installation and display details](START.txt).
- **Browser demo.** Run `python3 program/akwarium.py --weather-demo` from this checkout. Open the [aquarium panel](http://127.0.0.1:8765/) or the [HDMI layout](http://127.0.0.1:8765/hdmi). A simulated day lasts 22 seconds. Choose a storm, snow or outdoor weather from the panel.

The preview was tested on a Mac with live EPGD observations, simulated loss and recovery of the weather feed, and a process interruption during a SQLite write. The TFT renderer and both HDMI layouts were tested locally. Physical HDMI hot-plug with this preview is pending on the Pi.

## License

The source code is available under the [MIT License](LICENSE). Artwork, preview media and Matuzale branding are outside the scope of the software license. See the [third-party notices](program/THIRD_PARTY_NOTICES.md) for the Waveshare driver attribution and licence.

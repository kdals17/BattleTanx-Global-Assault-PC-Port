# MOD-001 foundation closeout

The owner accepted TheGh0stShip's BattleTanx PC port as the BattleTanx Modernized development foundation. The evaluated checkpoint is `3c074c3bd9e20e81c32a37b588a70ecd2073e128`.

The owner verified a native Linux build in an Ubuntu 24.04 Distrobox on Bazzite, a successful headless runtime test, working keyboard and 8BitDo controller input, completion of the first two campaign missions, pickups, and weapon cycling. The controller required `SDL_GAMECONTROLLERCONFIG_FILE` with the wootbeer mapping database. No crashes were reported during successful gameplay. Measured gameplay averaged 30.7 FPS, with 28.0 FPS at the 1% low and 12.3 FPS at the 0.1% low. Average GPU and CPU utilization were 17% and 6%.

The ROM-free cloud Release build succeeded. All six CTest checks and the repository safety check passed. The owner's local BrowserTanx reference archive holds diagnostics, performance logs, a controller mapping database, the repository checkpoint, and gameplay recording. Its reported size is approximately 27 MB.

Open items are the left trigger firing in place of the preferred right trigger, reliance on an external SDL2 mapping database, generic controller labels in settings, original 4:3 presentation, approximately 30 FPS gameplay, and unverified continuous-play duration and normal shutdown. These results support using the port as a development foundation. They do not establish completion of those open items.

The owner-supplied physical gameplay and performance results were not reproduced in the cloud. This closeout records the owner's report and the previously completed cloud build and test results.

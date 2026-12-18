# Wave 1 architecture

The desktop app runs capture and ONNX inference on independent threads. Bounded
queues keep newer samples when work falls behind. A shared monotonic timebase
keeps audio and video replay aligned. The asyncio loop consumes detections,
combines audio with video, and arbitrates announcements before sending them to
the desktop audio adapter. Speech runs in a separate cancellable process.

The pure Python and NumPy core handles tracking, geometry, terrain, event
history, fusion, and priority. ONNX Runtime, OpenCV, microphone capture and the
desktop speech backend stay behind desktop adapters. The depth model estimates
relative inverse depth. Terrain warnings use heuristics over this signal.

The watchdog reports camera quality, input loss, worker failures, and sustained
processing delays. If inference raises, it has a rolling restart budget.
A permanently blocked native call may survive in its daemon thread until the
process exits. The watchdog can report that stall while the other sensors are
still running.

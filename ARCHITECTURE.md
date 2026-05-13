For the Video Rewrite System in Real-Time Processing of Live Videos to Remove Bias from Both Parties

Questions to Answer:
- How do we effectively remove bias from the viewer's mind when they interact with a live video feed of another person?
  - Normalize races to a single race and use an averaged out face of all faces as the avatar face.
  - Normalize accent in real-time to a neutral accent, clearing out language in real-time to reflect both a neutral tone and a neutral set of English words.
- Nice to Have:
  - Preserve valuable insights that each viewer/listener may naturally pick up in the conversation; such as signs of psychopathy, etc, that may be relevant to the conversation, though do so very carefully, and with careful restrictions for usage of these advanced models.
  - Preserve measurements of empathy, and intelligent empathy, that can be measured using AI, including deep cognition that seem like wasteful computation, but might be relevant (less immediately useful, but if that prime thing has any juice could be interesting)

Implemented v0 scaffold:
- Scope is outgoing local media only: local camera and microphone are transformed before entering Google Meet or another video-call client.
- Video output is designed for OBS Virtual Camera at 640x480 and 30fps.
- Audio output is designed for BlackHole 2ch with 80ms processing chunks.
- Generative model code is not vendored. The app loads PersonaLive and Seed-VC through explicit adapter modules.
- Mock renderer and privacy-tone converter are available for diagnostics, tests, and latency plumbing, but they are not the final anti-bias model path.
- The privacy baseline disables raw media persistence, demographic inference, and empathy/autism scoring.

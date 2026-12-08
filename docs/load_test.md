# Load test, 8 December 2026

**Setup.** MacBook (Apple M2 family, 16 GB), gunicorn with 1 process and 8 threads, production settings, local
PostgreSQL, the real on-device models, test accounts each with their own sign-in. The hosted assistant was replaced
by a local stand-in. Everything ran on one machine, so there is no network or tunnel delay.

## Pages
| Load | Result |
|---|---|
| 100 visitors at once on public pages (2,000 requests) | all succeeded, 95% within 0.4 s |
| 60 members signing in at the same moment | all succeeded, slowest 2.1 s |
| 60 members browsing without pause (1,680 requests in 13 s) | all succeeded, slowest 0.7 s |

## Improvement: questions asked at the same moment
**Before:** every question waited for the model while holding one of the 8 server threads (measured with the
waitress server and 8 threads, because gunicorn had crashed in that run).
**Change:** at most 4 requests may use or wait for the model (`AI_MAX_QUEUE`); the rest are told to try again.
**After:** measured with gunicorn.

| Questions at once | Slowest home page before | after | Answered after | Asked to retry after |
|---|---|---|---|---|
| 5 | under 0.1 s | under 0.1 s | 4 | 1 |
| 10 | 13 s | under 0.1 s | 4 | 6 |
| 20 | 56 s | under 0.1 s | 4 | 16 |
| 30 | 120 s | under 0.1 s | 4 | 26 |

The trade-off: in a rush, some people must press Ask again instead of waiting.

## Failures found and fixed
- Planning a trip with the same name and start date twice gave a server error. It now shows a message.
- Two sign-ups with one username at the same moment gave a server error. It now shows "already exists".

## Not tested
The real hosted assistant, day-by-day drafts under load, a tunnel, and a Linux server.

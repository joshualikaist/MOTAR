# A7 isolated GPU memory preflight

PASS_WITH_LIMITS for exact output and allocated-memory reduction atN656, sourcee208c6a1. Search compares all102336candidate scores, command/state/futility/RNG; critic compares4096points×48nearest of205bars; LOScompares13positions×1600cells. All three are exact. Kernel0→0, every trackedbyte/HEAD unchanged, processended.

| Path | Native peak allocated MiB | Chunked peak allocated MiB |
| --- | ---: | ---: |
| search | 2743.07 | 480.05 |
| critic | 1499.83 | 152.45 |
| los | 706.29 | 148.63 |

These are isolated tensor-allocation peaks, not totaldevice capacity. The0.5s wholeGPUwatchdog samplingmissed shortallocationpeaks and must not be read as a maximum capacity bound. Fullpipeline capacity and secondacceptedPPOupdate remainNOT_TESTED. No efficacy/qualification claim. Originalnegativeattempts/checkpoint unchanged. Onlyafterindependentmetadataaudit andthisresultcommit doesonefreshA7continuationstart.

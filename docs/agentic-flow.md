# Agentic Flow: Supervisor Routing and Listing States (ch16)

This state diagram shows the supervisor's routing loop in `ListingSupervisor` and the listing status that follows it. The supervisor picks the next specialist that has not yet run, and the photo specialist is skipped when there are no photos. A listing reaches draft_ready only through the graph, and it can be published only after its owning realtor approves it.

```mermaid
stateDiagram-v2
    [*] --> Supervisor
    Supervisor --> Photos: photos not run and input exists
    Supervisor --> Pricing: next specialist not run
    Supervisor --> Disclosure: next specialist not run
    Supervisor --> Marketing: next specialist not run
    Photos --> Supervisor
    Pricing --> Supervisor
    Disclosure --> Supervisor
    Marketing --> Supervisor: screened copy replaces risky text
    Supervisor --> Assemble: all specialists done
    Assemble --> DraftReady: status draft_ready
    DraftReady --> Approved: realtor approves
    Approved --> Published: realtor publishes (status only)
    Published --> [*]
```

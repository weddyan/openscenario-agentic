# Contribute scenario prompts

A prompt describes the scenario and the measurements that distinguish a match.
Use English so the built-in terminology, retrieval ranking, and explicit
constraint parsers can recognize the details.

## Write a reproducible brief

1. **Road**. Name the layout and give driving lanes per direction. If a total
   is useful, state it separately and make both counts agree.
2. **Actors**. State the number of traffic participants besides Ego. Describe
   each actor in its own sentence with category, lane, speed, and position.
3. **Behavior**. Name the actor performing each action. State when it starts,
   what triggers it, and its target lane or speed.
4. **Duration**. State the minimum simulation duration separately from any
   event time. Include units throughout.

```text
Generate a straight highway scenario with 3 driving lanes in each direction
and 6 driving lanes total. Ego stays in the middle lane at 65 km/h.
A bus cruises 45 m ahead of Ego in the left lane at 72 km/h.
A truck trails Ego by 30 m in the right lane at 60 km/h.
The scenario should last at least 10 seconds in simulation.
```

For a junction, specify which distances are measured from the junction entry
and which are gaps from Ego. Express crossing directions relative to Ego. The
automatic junction planner currently covers straight-through vehicles. See
[Generation routes](../studio/agent/README.md#generation-routes) for scope.

## Change how the system prepares prompts

Start in [prompt_context.py](../studio/agent/prompt_context.py).
`prepare_prompt()` keeps the original brief in `request`, adds compact
retrieved `examples`, and returns explicit road, distance, and traffic
requirements for the compiler and checks.

| Change | Entry point |
| --- | --- |
| Make a source discoverable | [Corpus files and sidecars](../studio/retrieval/README.md#index-a-corpus) |
| Change common request context | [`prepare_prompt()`](../studio/agent/prompt_context.py) |
| Support a scene action or representation | [Typed generation and checks](../studio/agent/README.md#generation-routes) |
| Change instructions for a generation route or grading | [`generate()`](../studio/agent/pipeline.py) |
| Change how instructions and schema go over HTTP | [`ask()`](../studio/agent/model.py) |

For a new measurable constraint, exercise both the positive case and a similar
scenario that violates it. Check the compiled XML and measured evidence
where applicable. For model-related debugging, expand **Model messages** in
the completed or failed run and inspect the requests for each stage.

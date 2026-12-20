# A general form for AI agents

Status: active. Companion to a Medium essay. The essay argues that the
named architectures of language-model agents are one loop, and that they
differ in a few functions around a store of entries. This study holds the
loop, the scripted designs, the checks and the figures the essay uses. It
calls no language model and uses no external data.

## Question

Can the named agent architectures be written as changes to six functions
(read, propose, gate, act, write, halt) around one store, and what follows
for context cost, teams of agents and crash recovery?

## Design

One part, [`one-loop`](parts/one-loop/README.md), standard library only
except for the figures:

1. **Designs.** Ten designs (ReAct, a fixed workflow, plan first,
   Reflexion, compaction, paging memory, an orchestrator with workers,
   debate, an approval gate and a gate that closes after untrusted text)
   run through the same unmodified `run` function with scripted models.
2. **Teams.** A thousand random teams of two to six agents, with random
   visibility, fixed or note-driven speaker order and 30 turns each, are
   written twice: as objects with private histories, and as one store
   with a read that filters by row of a visibility matrix. Every context
   is compared.
3. **Read costs.** Context length and cost of four read functions over
   200 turns, from assumed token sizes and a cached-token price of one
   tenth of a fresh token.
4. **Crash windows.** One turn with one outside effect is crashed at every
   point under four orders of writing and acting, restarted from the
   store, and the effects are counted.
5. **Catalogue.** A hand classification of 22 named designs by the
   functions they change relative to ReAct.

## Limitations

- The scripted models are deterministic functions of their context. Items
  1 and 2 show that the designs have the same structure. They say nothing
  about how well any design performs with a real model.
- The token sizes in item 3 are assumptions. The price ratio is the one
  quoted by the Manus team in July 2025. Cache-write surcharges, cache
  expiry and output tokens are left out.
- Item 4 assumes that a receiver given the same key twice ignores the
  second request. Without that the third order also allows a duplicate,
  which the stored intent makes visible.
- Item 5 is the author's reading of the cited papers at a coarse
  resolution.
- The separate-context comparison drawn in one figure is transcribed from
  Ruiz Luyten et al. (2026), arXiv:2612.28759v1, Table 3. It is not
  reproduced here.

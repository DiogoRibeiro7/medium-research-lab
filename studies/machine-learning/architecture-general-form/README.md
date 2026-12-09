# A general form for model architectures

Status: active. Companion to a Medium essay. The essay argues, without
hedging, that model architectures are assembled from a small set of
components and that named models are particular assemblies. This study
holds the figures and the numerical checks the essay quotes. It uses no
external data.

## Question

Can the named neural architectures and the named classical models be
written as fillings of one block with a few slots (feature map, mixing
across positions, mixing within a position, joins, sharing pattern), and
which identities between them can be checked numerically?

## Design

One part, [`brick-catalogue`](parts/brick-catalogue/README.md), with a
single seeded script:

1. **Mixing matrices.** Eight ways of mixing information across 16
   positions written as 16 × 16 matrices (pooling minus the input,
   convolution, the real part of the Fourier transform, GCN propagation,
   a time-invariant diagonal state space model, a selective state space
   model, causal linear attention, causal softmax attention). For the four
   causal mixers, the rank of the lower-left 8 × 8 block is computed and
   compared with the bound implied by the state or feature size.
2. **Kernel smoother as attention.** A Gaussian Nadaraya-Watson smoother
   and the same smoother computed as softmax attention with a key bias,
   compared to machine precision. Random Fourier features as a layer with
   frozen weights: kernel approximation error against the number of units.
3. **Boosting and residual networks.** L2 gradient boosting with depth-2
   trees against a residual network with weak tanh blocks, trained end to
   end and trained block by block against a fixed readout, on the same
   simulated data. Backpropagation is checked against central differences.
4. **Bill of materials.** A hand classification of 25 named models
   against 17 kinds of component, with the first year each kind appears
   in the list.

## Limitations

- The classification in item 4 is the author's reading of the cited
  papers at a coarse resolution. Finer distinctions (selective against
  time-invariant state spaces, additive against dot-product attention)
  sit inside one column. The finding that no column first appears after
  2017 holds at this resolution only.
- Items 1 to 3 are illustrations on simulated inputs with seeded random
  weights. They check identities and structural properties, not the
  performance of any model on real tasks.
- The performance figures quoted in the essay (PoolFormer, FNet,
  ConvNeXt, DiT, Jamba) come from the cited papers and are not
  reproduced here.

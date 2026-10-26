# OMR References: Relevance Summary

Oct 23, 2026 · @David Mor Ofek

## Main conclusion

No published paper has a general LLM read full real scanned pages into kern or MusicXML and scores it with OMR metrics. That gap is the thesis contribution. The literature supports four claims:

1. **Specialized OMR models collapse on real scans.** SMT++ zero-shot on the Polish pages: SER 65.4%. SMT on real piano scans (Sheet Music Benchmark): OMR-NED 57.4. OLiMPiC on real IMSLP scans without augmentation: SER 59.9%.
2. **Frontier LLMs used directly fail even worse.** Every paper that tried it agrees (section 6).
3. **Our approach is new.** An LLM reads each system or bar, guided by an explicit rules handbook, with checking agents, and is scored on real pages with standard metrics.
4. **Reference transcriptions contain errors**, which caps any measured score (section 7).

All statements below come from papers read in full text, except where marked otherwise. SER = symbol error rate; OMR-NED = an edit distance on the score. Lower is better for both.

## 1. The baseline: SMT and SMT++

SMT++ is the model to beat. Published IJCV version, Polish corpus: zero-shot SER 65.4%, LER 78.9%; fine-tuned SER 25.8%, LER 58.2%.

**[SMT](https://arxiv.org/abs/2402.07596) (Ríos-Vila, Calvo-Zaragoza, Paquet; ICDAR 2024)**

- Image-to-\*\*kern transformer that reads one system at a time (ConvNeXt encoder, 8-layer decoder, 2D positional encoding).
- Strong on synthetic data: SER 5.1% on GrandStaff, 6.2% on synthetically distorted "camera" images, 1.4% on quartets.
- Limits: single system only, synthetic training only, and most errors are pitches and accidentals, the same areas we measure.

**[SMT++](https://link.springer.com/article/10.1007/s11263-025-02654-6) (IJCV 2026), the direct baseline**

- Full-page version, trained with a three-stage curriculum on synthetic pages.
- The Polish set in the paper: 117 scanned pages from the Chopin Institute, 5-fold cross-validation.

Table 6 of the published version, average % ± standard deviation, 5-fold cross-validation ([IJCV 2026](https://link.springer.com/article/10.1007/s11263-025-02654-6)):

| Model | Polish CER | Polish SER | Polish LER | Mozarteum SER | Mozarteum LER |
| --- | --- | --- | --- | --- | --- |
| SMT++ fine-tuned | 19.6 ± 2.9 | 25.8 ± 5.2 | 58.2 ± 3.2 | 14.1 ± 3.9 | 28.2 ± 3.6 |
| System-level SMT fine-tuned | 32.1 ± 3.3 | 33.7 ± 4.9 | 64.8 ± 3.6 | 21.5 ± 4.0 | 39.3 ± 2.9 |
| TrOMR | 48.7 ± 3.3 | 53.2 ± 2.7 | 88.0 ± 3.8 | 25.7 ± 2.7 | 44.9 ± 3.6 |
| SoundSlice (commercial) | 43.1 ± 8.5 | 54.9 ± 11.1 | 66.6 ± 9.6 | 34.5 ± 2.7 | 50.1 ± 3.7 |
| SMT++ zero-shot | 53.2 ± 7.5 | 65.4 ± 11.3 | 78.9 ± 10.5 | 38.9 ± 2.1 | 70.8 ± 3.0 |
| Oemer | 68.0 ± 1.3 | 75.2 ± 2.2 | 100.0 | 90.3 ± 6.8 | 100.0 |
| PhotoScore (commercial) | 73.3 ± 16.3 | 83.3 ± 16.3 | 100.0 | 70.3 ± 12.4 | 100.0 |
| Audiveris | 93.7 | 94.9 ± 8.2 | 100.0 | 94.6 ± 4.0 | 100.0 |

The earlier arXiv v3 reported different numbers (Polish SER 58.1 zero-shot, 16.6 fine-tuned); cite the published version.

- Folds are split at piece level, so no work appears in both training and test. Fine-tuning uses fewer than 100 pages per fold.
- PhotoScore succeeded on only 75% of Polish pages and Audiveris on 86%; all other systems on 100%.
- arXiv v3 also reported that 17% of the Polish vocabulary is missing from GrandStaff (lower-bound zero-shot SER 48.7%) and that zero-shot output never writes slurs; that table is not in the published version.
- **Relevance:** our pipeline needs no fine-tuning, so compare against both 65.4 and 25.8 SER, computed the same way (bekern) on the 50 benchmark pages.

## 2. Theory and surveys

These papers frame the theory chapter: why music is harder than text, and why evaluation needs several measures.

| Paper | Key content | Relevance to us |
| --- | --- | --- |
| [Understanding OMR](https://arxiv.org/abs/1908.03608) (Calvo-Zaragoza, Hajič, Pacha; ACM CSUR 2020) | Standard definition of OMR; classic pipeline: preprocessing, object detection, assembly, encoding. Music is 2D, with long-distance relations and context-dependent meaning (clefs, accidentals). No accepted error measure. | Theory chapter. Our system and bar split with agents is a modern form of the classic pipeline. |
| [Shatri & Fazekas](https://arxiv.org/abs/2006.07885) (2020) | Open challenges: piano scores, poor image quality, little real data, no standard metrics. End-to-end learning seen as the goal. | Supports the claim that scanned and photographed scores are unsolved. |
| [Byrd & Simonsen](https://doi.org/10.1080/09298215.2015.1045424) (JNMR 2015) | Evaluation "in the dark ages". 4 notation complexity levels, 5 image quality levels, 7 error types. One system scores 95% on simple counts but 11% at a high level. | Justifies reporting several measures (pitch, rhythm, slurs, ties, beams), as we do. |
| [Hajič et al.](https://bpb-us-e1.wpmucdn.com/wp.nyu.edu/dist/2/2294/files/2016/07/289_Paper.pdf) (ISMIR 2016) | 15 annotators judged correction effort; TEDn agrees best (Spearman 0.70). | Supports structural measures over character counts alone. |

## 3. Modern end-to-end models

Transcoda gives an OMR-NED baseline on exactly our dataset; Legato 2 confirms that splitting the page into systems works.

| Model | What it is | Key results | Relevance to us |
| --- | --- | --- | --- |
| [OLiMPiC / Zeus](https://arxiv.org/abs/2403.13763) (Mayer et al., ICDAR 2024) | CNN + BiLSTM, one system at a time, LMX output | Real IMSLP flatbed scans: SER 59.9% without augmentation, 17.7% with. Tuplets are a weak point. | Real-scan gap; no phone photos. |
| [Legato](https://arxiv.org/abs/2506.19065) (2025) | Llama vision encoder + decoder, ABC output | Camera and IMSLP sets: OMR-NED 30 to 60, against 94 to 98 for SMT++. 10% of outputs could not be converted. | A VLM backbone, but trained specifically for OMR. |
| [Legato 2](https://arxiv.org/abs/2607.05769) (2026) | YOLO system detection, then a VLM per system | Best published: OMR-NED 31.6 on camera quartets, 34.2 on IMSLP piano. | Confirms the system split that our pipeline also uses. |
| [Transcoda](https://arxiv.org/abs/2605.10835) (Dratschuk & Swoboda, 2026) | 59M-parameter \*\*kern model, synthetic training | Real Polish pages (btrkeks/polish-scores, 102 pages), zero-shot OMR-NED: Transcoda 63.97, SMT++ 80.16, Legato 86.73. | **Same dataset as ours.** Report OMR-NED next to SER to compare directly. |

Transcoda errors: voices splitting and merging, loops, dense textures, ink bleeding through. Its normalization drops courtesy accidentals.

## 4. Scanned and photographed scores

Models trained on clean synthetic images lose most of their accuracy on real or degraded images.

| Paper | Key results | Relevance to us |
| --- | --- | --- |
| [Camera-PrIMuS](http://ismir2018.ircam.fr/doc/pdfs/33_Paper.pdf) (Calvo-Zaragoza & Rizo, ISMIR 2018) | Single-line melodies with 12 synthetic distortions. Trained clean, tested distorted: SER rises from about 3% to 44% to 60%. | Distortion is synthetic, not real photos. |
| [Tuggener et al.](https://doi.org/10.5334/tismir.157) (TISMIR 2024) | Symbol detection on real scans and photos: 36% to 74% only after training with synthetic notation over real blank paper. Fails when staff-line spacing is outside 8 to 12 px. | Quantifies the synthetic-to-real gap, the core of our argument. |
| [Mayer, Hajič et al.](https://arxiv.org/abs/2606.09479) (2026) | Real handwritten piano manuscripts: synthetic data helps, but some real in-domain data stays necessary. | Abstract only read. |

## 5. Evaluation and data

Use OMR-NED (via musicdiff) on the 50 benchmark pages, alongside SER for comparison with SMT++.

| Source | Key content | Relevance to us |
| --- | --- | --- |
| [Sheet Music Benchmark](https://arxiv.org/abs/2506.10488) (ISMIR 2025) | 685 real scanned pages. Defines OMR-NED = (I+D)/(N1+N2). SMT on piano: OMR-NED 57.4, SER 31.4. | The standard metric. |
| musicdiff (Chapman, from Foscarin's music-score-diff) | Tool that computes OMR-NED as JSON. Underlying paper: Foscarin et al., DLfM 2019. | Use it to score our runs. Foscarin paper not yet read. |
| PRAIG/polish-scores dataset card (Hugging Face) | 117 pages with ekern transcriptions; no documentation of how transcriptions were made, no license, no citation. | Supports the ground-truth error chapter. |

## 6. Native LLMs and agents on scores

Frontier LLMs reason well once they have symbols, but fail at reading the notation from an image. Splitting the task up is what helps.

### Native use: a raw model, an image and a prompt

| Source | Model | Result |
| --- | --- | --- |
| [Legato 2](https://arxiv.org/abs/2607.05769) | Gemini 3.1 Pro, three examples in the prompt | OMR-NED 89 to 94. Paper: frontier models "fail at sheet music recognition". |
| [MusiXQA](https://arxiv.org/abs/2506.23009) | GPT-4o | 4% on its transcription task; a small model trained on kern+ output reaches 68%. |
| [MSU-Bench](https://aclanthology.org/2026.acl-long.493.pdf) (ACL 2026), the only formal benchmark with Claude | Claude Opus 4 | Best visual score, 24.2%, against 41.3% when the same score is given as text. Models fail to locate bars and hallucinate. |
| [SSMR-Bench](https://arxiv.org/abs/2509.04059) | Gemini 2.5 Pro | 55% on images vs 94% for a model given ABC text. RL took Qwen-7B from 42% to 71% on images. |
| [WildScore](https://arxiv.org/pdf/2509.04744) | GPT-4.1-mini | 68.3% with the image vs 65.8% without. ABC rebuild works only on short single-staff excerpts; some open models do worse with the image. |
| [MusICA-MetaBench](https://arxiv.org/abs/2607.06015) | Gemini 3.1 Pro | 35%, with chance at 20%. |
| [Carone et al.](https://arxiv.org/html/2510.22455v1) (no images) | Gemini 2.5 Pro | Chord quality 97.7% from MIDI text vs 47.7% from audio. |
| [Yennie Jun blog](https://www.artfish.ai/p/can-ai-read-music-part-2) (2026, not peer reviewed) | Claude Opus 4.7, GPT 5.4, Gemini 3 Pro | Key and time signatures mostly right; individual notes mostly wrong. |

### Agents and decomposition

| Source | What it does | Result |
| --- | --- | --- |
| [MuseAgent](https://arxiv.org/abs/2601.11968) | Splits the score into bars, uses an OMR tool, then an LLM | Edit distance 18 vs 655 for GPT-4V. |
| [Legato 2](https://arxiv.org/abs/2607.05769) | VLM answers questions after OMR | MusiXQA accuracy 71 to 93 for Gemini once given OMR output. |
| [omr-notes](https://github.com/Neanderthal/omr-notes) (GitHub) | Claude runs Audiveris or oemer and checks the render | Claude does not read the notes itself; no measurements. |

### What sets our approach apart

- In every agent work found, an external OMR engine reads the notes. In ours, the LLM itself reads the notes.
- It works on cropped systems and bars, follows a written rules handbook (the YAML), and checking agents review its output without seeing the reference.
- Development results so far: pitch accuracy 92% to 99%; normalized SER 1.5% to 15.9%, against 65.4% (zero-shot) and 25.8% (fine-tuned) for SMT++ in the published version.
- Caveat: our SER must be computed exactly as in SMT++ before claiming this; also compute OMR-NED on the 50 benchmark pages.

## 7. Errors in reference transcriptions

Part of every reported error rate is noise in the reference; the thesis should measure that share.

- **[de Clercq, "Pitfalls and Windfalls in Corpus Studies of Pop/Rock Music"](https://www.midside.com/publications/declercq_2017e_euromac9_pitfalls.pdf) (EuroMAC 2017):** experts transcribing the same music do not fully agree: about 97% on key, 94% on chord root, 92% on Roman numerals. Recommends several annotators and reporting disagreement.
- **Our findings:** on page 60, 5 of the 7 pitch "errors" were errors in the reference. On page 99 the reference has 20 bars while the page shows 16.
- **SMT++:** 17% of the Polish vocabulary is missing from its training data (arXiv v3 only).
- The Polish dataset card does not document how its transcriptions were made (section 5).

## 8. Not yet read

These are found or downloaded but not read, so they are not summarized.

- [ ] Rebelo et al. 2012, OMR state of the art (downloaded)
- [ ] Bainbridge & Bell 2001, The challenge of OMR
- [ ] GrandStaff, Ríos-Vila et al., IJDAR 2023
- [ ] Implicit layout-aware transformer for full-page OMR, IJMIR 2025
- [ ] Foscarin et al. 2019, diff procedure for music scores
- [ ] [An OMR Tool for String Quartets](https://arxiv.org/abs/2610.24530) (arXiv, October 2026)
- [ ] [Lyrics extraction from folk music sheets using VLMs](https://link.springer.com/chapter/10.1007/978-3-031-73497-7_8) (Springer chapter)
- [ ] Confirm whether the intended de Clercq article is the EuroMAC 2017 one

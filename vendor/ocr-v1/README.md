# Local receipt OCR dependencies

The app downloads these static files from its own origin only when OCR is used. It passes resized image bytes to a local browser worker. The original photo and output text are not uploaded or persisted by the OCR module. On a fresh install the first photo scan requires the assets; the service worker can reuse them offline afterward. No language asset is included in the shell's install cache.

| Files | Origin |
| --- | --- |
| `worker.min.js`, `worker.min.js.LICENSE.txt` | Unmodified `dist` files from [Tesseract.js 6.0.1](https://github.com/naptha/tesseract.js/tree/v6.0.1), npm `tesseract.js@6.0.1` (Apache-2.0 and bundled notices). |
| `tesseract-core-lstm.js`, `tesseract-core-lstm.wasm` | Unmodified [Tesseract.js-core 6.0.0](https://github.com/naptha/tesseract.js-core/tree/v6.0.0), npm `tesseract.js-core@6.0.0`; its `third_party` gitlinks pin the compiled dependencies (see the adjacent notices and licenses). LSTM-only non-SIMD build. |
| `{rus,eng}.traineddata.gz` | Models from official [tessdata_fast commit `87416418657359cb625c412a48b6e1d6d41c29bd`](https://github.com/tesseract-ocr/tessdata_fast/tree/87416418657359cb625c412a48b6e1d6d41c29bd), byte-identical after gzip decompression (compression: `gzip -n -9`; Apache-2.0). |

Runtime fetches are limited to the five files shown above (the worker’s license is not executable or fetched by OCR). The app adapter at `../../receipt-ocr.js` uses the pinned 6.0.1 worker message protocol so it can reliably cancel a loading or actively recognizing worker.

Runtime SHA-256:

```text
38645599043239c0eb6db08a6504a92dcdc292200535f3e9339cd77c4443b842  worker.min.js
48a3ee8e00924cb8c7f0cc0d099b1318fea120af56b3ee8fb3a70dd2311806c2  tesseract-core-lstm.js
220e2e87551edccb85519796a170469f8ab2a8055216789e3b8b1ada18b7bc2b  tesseract-core-lstm.wasm
96ee63cb5fdc4eec75314ef05f82c61b1f99f73136931977dc4c86b4f9189eae  rus.traineddata.gz
2a66ec904bc0e7657b27e200a874c01e1bc8a58b756cbbaa9afbae736fa50edc  eng.traineddata.gz
```

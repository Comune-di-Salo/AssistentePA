# Licenze e componenti di terze parti

La build Windows ufficiale utilizza React 19, Vite, Electron, PyMuPDF e Ghostscript. React è distribuito con licenza MIT: https://github.com/facebook/react .

Le librerie Python sono installate durante la build e incluse nel pacchetto Windows tramite PyInstaller. **Verificare la licenza AGPL/commerciale di PyMuPDF prima della distribuzione presso il Comune**: https://pymupdf.readthedocs.io/en/latest/about.html .

La conversione PDF/A-2b usa **Ghostscript**, distribuito da Artifex Software secondo la licenza **GNU AGPLv3**, salvo licenza commerciale separata. Il workflow scarica e include la distribuzione Windows di Ghostscript nel pacchetto eseguibile. L'impiego e la redistribuzione di tale componente richiedono il rispetto delle condizioni di licenza, inclusi gli eventuali obblighi sul codice sorgente e sugli avvisi di copyright. Non distribuire a terzi senza un controllo delle licenze da parte dell'ente. Riferimenti: https://ghostscript.com/licensing/ e https://www.gnu.org/licenses/agpl-3.0.html .

La validazione indipendente PDF/A può essere svolta con veraPDF, che **non è inclusa** nell'eseguibile: https://verapdf.org/ .

Le quattro copie dei modelli PDF sono allegati forniti dall'utente, senza compilazioni, e la loro eventuale pubblicazione necessita autorizzazione dell'ente.

## MIT License (per gli asset React inclusi)

Copyright (c) Meta Platforms, Inc. and affiliates.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


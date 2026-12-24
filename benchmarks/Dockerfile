FROM node:24-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv curl ca-certificates && rm -rf /var/lib/apt/lists/*
ENV PATH="/opt/env/bin:${PATH}" OMP_NUM_THREADS=4 ORT_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false HF_HUB_DISABLE_XET=1
RUN python3 -m venv /opt/env && pip install --no-cache-dir torch==2.9.1+cpu --extra-index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir transformers==5.6.2 onnxruntime==1.32.0 huggingface_hub==1.33.0 numpy==2.4.6 scikit-learn==1.9.1 tokenizers==0.22.2
WORKDIR /work
COPY packages/prompt-guard/dist/ packages/prompt-guard/dist/
COPY data/base.bin data/tiny.bin data/
COPY benchmarks/*.py benchmarks/*.mjs benchmarks/
ENTRYPOINT ["python"]

export O=$PWD R=$(realpath ../../../..) H=/home/aipss/PetFeeder
export TMPDIR=$O MPLCONFIGDIR=$O/.cache XDG_CACHE_HOME=$O/.cache YOLO_CONFIG_DIR=$O/.yolo YOLO_OFFLINE=true CUDA_VISIBLE_DEVICES='' OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$R/reference/esp-detection:$R/tools/vision_debugger
Y=/home/aipss/miniconda3/envs/yolo_env/bin/python
F=$R/firmware/petfeeder
mkdir -p .yolo/Ultralytics

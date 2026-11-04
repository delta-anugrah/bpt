# First-time server setup (docs/deploy-prep.md). Variables are exported to tools/pasang_server.sh, whose header
# lists them all. From a terminal a bare `make setup-cloud` / `make setup-onprem` asks for what is missing.
#   make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]
#   make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT=
#        SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]
export SITE DEV_EMAIL ADMIN_EMAIL PEMILIK REPLIKASI_EMAIL TOKEN_KE SANDI_KE JADWAL BENCH_CMD BPT_BENCH
export SALINAN_URL SALINAN_TOKEN SALINAN_SERTIFIKAT SALINAN_KUNCI SALINAN_CA SALINAN_PROXY SALINAN_NANTI

.DEFAULT_GOAL := help
.PHONY: help setup-cloud setup-onprem

help:
	@echo "make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]"
	@echo "make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT= SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]"
	@echo "From a terminal, a bare make setup-cloud / make setup-onprem asks for each missing variable."
	@echo "Every variable is explained in the header of tools/pasang_server.sh."

setup-cloud:
	tools/pasang_server.sh cloud

setup-onprem:
	tools/pasang_server.sh onprem

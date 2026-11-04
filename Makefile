# bpt on your own computer (README.md "Make commands"; tools/lokal.sh does the work):
#   make up        bpt as the demo runs it, in Docker, with the sample data (DATA CONTOH). The first run builds the
#                  image from this repo and sets the site up (30-60 min); later runs only start it.
#                  http://bpt-docker.localhost:8090, logins in .local/akun-demo.txt
#   make down      stop it; the data stays
#   make update    after git pull: rebuild the image from this repo and migrate; the data stays
#   make dev       for coding: the bench (BPT_BENCH, default ../bpt-bench beside this repo): its MariaDB, then
#                  bench start (what an earlier one left running is stopped first)
#
# First-time server setup (docs/deploy-prep.md). Variables are exported to tools/pasang_server.sh, whose header
# lists them all. From a terminal a bare `make setup-cloud` / `make setup-onprem` asks for what is missing.
#   make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]
#   make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT=
#        SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]

# The bench beside this repo, as on the original Mac (~/Desktop/bpt and ~/Desktop/bpt-bench); an environment value wins
BPT_BENCH ?= $(abspath $(CURDIR)/../bpt-bench)
export SITE DEV_EMAIL ADMIN_EMAIL PEMILIK REPLIKASI_EMAIL TOKEN_KE SANDI_KE JADWAL BENCH_CMD BPT_BENCH
export SALINAN_URL SALINAN_TOKEN SALINAN_SERTIFIKAT SALINAN_KUNCI SALINAN_CA SALINAN_PROXY SALINAN_NANTI

.DEFAULT_GOAL := help
.PHONY: help up down update dev setup-cloud setup-onprem

help:
	@echo "On your computer (README.md \"Make commands\"):"
	@echo "  make up        bpt in Docker as the demo runs it, with DATA CONTOH: the first run sets it up (30-60 min),"
	@echo "                 later runs only start it (http://bpt-docker.localhost:8090, logins in .local/akun-demo.txt)"
	@echo "  make down      stop it; the data stays"
	@echo "  make update    after git pull: rebuild the image from this repo and migrate; the data stays"
	@echo "  make dev       for coding: the bench's MariaDB, then bench start in $(BPT_BENCH)"
	@echo "First-time server setup (docs/deploy-prep.md):"
	@echo "  make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]"
	@echo "  make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT= SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]"
	@echo "  From a terminal, a bare make setup-cloud / make setup-onprem asks for each missing variable."
	@echo "  Every variable is explained in the header of tools/pasang_server.sh."

up:
	@tools/lokal.sh up

down:
	@tools/lokal.sh down

update:
	@tools/lokal.sh update

dev:
	@tools/lokal.sh dev

setup-cloud:
	tools/pasang_server.sh cloud

setup-onprem:
	tools/pasang_server.sh onprem

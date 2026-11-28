# bpt on your own computer (README.md "Make commands"; tools/lokal.sh does the work):
#   make setup     the first time after a clone: asks whether the setup wizard is filled automatically or by hand in
#                  the browser, its company and abbreviation (default PT Sumedang Indah / SMD), and the accounts of
#                  each role (typed passwords), then builds the image from this repo
#                  and sets the site up in Docker with the sample data (DATA CONTOH), 30-60 min.
#   make up        start it again (seconds); without make setup it says to run that first.
#                  http://bpt-docker.localhost:8090
#   make akun      new accounts or new passwords (the same questions as make setup)
#   make api-key   set or replace an API key (asks which; NAME=<key> skips that), hidden prompt
#   make api-keys  list the API keys: set (last 4 characters) or empty
#   make down      stop it; the data stays
#   make update    after git pull: rebuild the image from this repo and migrate; the data stays
#   make reseed    after make update changed station layouts: sample data wiped and reseeded on them (DAYS=7,
#                  HAPUS_CONTOH=bpt-docker.localhost confirms); accounts, Alokasi and SPK stay
#   make dev       for coding: the bench (BPT_BENCH, default ../bpt-bench beside this repo): its MariaDB, then
#                  bench start (what an earlier one left running is stopped first)
#
# First-time server setup (docs/deploy-prep.md). Variables are exported to tools/pasang_server.sh, whose header
# lists them all. From a terminal a bare `make setup-cloud` / `make setup-onprem` asks for what is missing.
#   make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [ADMIN_EMAIL=<email>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]
#   make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT=
#        SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]

# The bench beside this repo, as on the original Mac (~/Desktop/bpt and ~/Desktop/bpt-bench); an environment value wins
BPT_BENCH ?= $(abspath $(CURDIR)/../bpt-bench)
export SITE DEV_EMAIL ADMIN_EMAIL PEMILIK REPLIKASI_EMAIL TOKEN_KE SANDI_KE JADWAL BENCH_CMD BPT_BENCH
export SALINAN_URL SALINAN_TOKEN SALINAN_SERTIFIKAT SALINAN_KUNCI SALINAN_CA SALINAN_PROXY SALINAN_NANTI

.DEFAULT_GOAL := help
.PHONY: help setup up akun api-key api-keys down update reseed dev setup-cloud setup-onprem

help:
	@echo "On your computer (README.md \"Make commands\"):"
	@echo "  make setup     first time after a clone: wizard (automatic or by hand), its company, the accounts of each role,"
	@echo "                 then bpt in Docker with DATA CONTOH (30-60 min)"
	@echo "  make up        start it again (http://bpt-docker.localhost:8090)"
	@echo "  make akun      new accounts or new passwords"
	@echo "  make api-key   set or replace an API key (asks which; NAME=<key> skips that), typed at a hidden prompt"
	@echo "  make api-keys  list the API keys: set (last 4 characters) or empty"
	@echo "  make down      stop it; the data stays"
	@echo "  make update    after git pull: rebuild the image from this repo and migrate; the data stays"
	@echo "  make reseed    after an update that changed station layouts: sample data wiped and reseeded (DAYS=7;"
	@echo "                 HAPUS_CONTOH=bpt-docker.localhost confirms); accounts, Alokasi and SPK stay"
	@echo "  make dev       for coding: the bench's MariaDB, then bench start in $(BPT_BENCH)"
	@echo "First-time server setup (docs/deploy-prep.md):"
	@echo "  make setup-cloud SITE=<site> DEV_EMAIL=<email> [PEMILIK=<csv>] [ADMIN_EMAIL=<email>] [REPLIKASI_EMAIL=] [TOKEN_KE=] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]"
	@echo "  make setup-onprem SITE=<site> DEV_EMAIL=<email> ADMIN_EMAIL=<email> [SALINAN_URL= SALINAN_TOKEN= SALINAN_SERTIFIKAT= SALINAN_KUNCI= SALINAN_CA= SALINAN_PROXY=] [SALINAN_NANTI=1] [SANDI_KE=] [JADWAL=0] [BENCH_CMD=] [BPT_BENCH=]"
	@echo "  From a terminal, a bare make setup-cloud / make setup-onprem asks for each missing variable."
	@echo "  Every variable is explained in the header of tools/pasang_server.sh."

setup:
	@tools/lokal.sh setup

up:
	@tools/lokal.sh up

akun:
	@tools/lokal.sh akun

api-key:
	@NAME=$(NAME) tools/lokal.sh api-key

api-keys:
	@tools/lokal.sh api-keys

down:
	@tools/lokal.sh down

update:
	@tools/lokal.sh update

reseed:
	@DAYS=$(DAYS) HAPUS_CONTOH=$(HAPUS_CONTOH) TANPA_HAPUS=$(TANPA_HAPUS) tools/lokal.sh reseed

dev:
	@tools/lokal.sh dev

setup-cloud:
	tools/pasang_server.sh cloud

setup-onprem:
	tools/pasang_server.sh onprem

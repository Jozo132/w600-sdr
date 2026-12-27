all: test

test:
	python3 tests/test_codec.py
	node tests/fft.cjs

WEB_REV = 6995ed78915a034be54be68abf986d608d7624c4
web: test native
	git init -q build/esp-web-sdr
	git -C build/esp-web-sdr fetch --depth=1 https://github.com/ESPARGOS/esp-web-sdr.git $(WEB_REV)
	git -C build/esp-web-sdr checkout -q --detach $(WEB_REV)
	$(MAKE) site

.PHONY: all test web

native: build/radio.bin

build/radio.bin: firmware/radio.c firmware/ram.ld Makefile
	mkdir -p build
	arm-none-eabi-gcc -mcpu=cortex-m3 -mthumb -Os -Wall -Werror -fpie -ffreestanding -nostdlib -Wl,-Tfirmware/ram.ld,-e,run,--build-id=none $< -o build/radio.elf
	arm-none-eabi-objcopy -O binary -j .text -j .rodata build/radio.elf $@
	test "$$(arm-none-eabi-nm build/radio.elf | awk '/ T run$$/{print $$1}')" = 00000000

.PHONY: native

site: native
	python3 host/site.py

serve: site
	python3 -m http.server 8766 --bind 127.0.0.1 --directory build/site

.PHONY: site serve

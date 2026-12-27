all: test

test:
	python3 tests/test_codec.py

WEB_REV = 6995ed78915a034be54be68abf986d608d7624c4
web: test
	git init -q build/esp-web-sdr
	git -C build/esp-web-sdr fetch --depth=1 https://github.com/ESPARGOS/esp-web-sdr.git $(WEB_REV)
	git -C build/esp-web-sdr checkout -q --detach $(WEB_REV)

.PHONY: all test web

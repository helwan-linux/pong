# Maintainer: Saeed Badreldin <saeed@helwanlinux.org>

pkgname=hel-pong
pkgver=1.0.0
pkgrel=1
pkgdesc="Ultimate Pong game for Helwan Linux"
arch=('x86_64')
url="https://github.com/helwan-linux/helwan-games"
license=('MIT')
depends=('python' 'python-pygame')

source=("Pong.py" "hel-pong.png" "hel-pong.desktop")
sha256sums=('SKIP' 'SKIP' 'SKIP')

package() {
    install -Dm755 "Pong.py" \
        "$pkgdir/usr/bin/hel-pong"

    install -Dm644 "hel-pong.png" \
        "$pkgdir/usr/share/pixmaps/hel-pong.png"

    install -Dm644 "hel-pong.desktop" \
        "$pkgdir/usr/share/applications/hel-pong.desktop"
}

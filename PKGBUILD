# Maintainer: Saeed Badreldin <saeed@helwanlinux.org>

pkgname=hel-pong
pkgver=2.0.0
pkgrel=1
pkgdesc="Ultimate Pong game for Helwan Linux (CPU levels, 2 players, power-ups)"
arch=('x86_64')
url="https://github.com/helwan-linux/pong"
license=('MIT')
depends=('python' 'python-pygame')

source=("git+https://github.com/helwan-linux/pong.git")
sha256sums=('SKIP')

package() {
    cd "pong"
    
    install -Dm755 "Pong.py" \
        "$pkgdir/usr/bin/hel-pong"

    install -Dm644 "hel-pong.png" \
        "$pkgdir/usr/share/pixmaps/hel-pong.png"

    install -Dm644 "hel-pong.desktop" \
        "$pkgdir/usr/share/applications/hel-pong.desktop"
}

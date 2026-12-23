#!/usr/bin/env bash
# 復元用の起動メニューと本体の時計を直し、結果を出す。何度実行しても同じ結果になり、片方が失敗しても、もう片方は進む。
# 使い方: sudo bash ~/.local/share/chezmoi/system/boot-menu-and-clock.sh
# 戻し方: sudo sh -c 'systemctl stop grub-btrfsd.service; systemctl disable hwclock-save.service; rm -f /etc/systemd/system/hwclock-save.service; systemctl daemon-reload; pacman -Rns --noconfirm inotify-tools'
set -u
[ "$(id -u)" = 0 ] || { echo "sudo で実行してください" >&2; exit 1; }
left=()
gap() { local t; if t=$(hwclock --show); then echo $(($(date +%s) - $(date -d "$t" +%s))); else echo 不明; fi; }

# 起動メニュー: grub-btrfsd は inotifywait が無いと起動できず、スナップショットが増えてもメニューに載らない。
# 手元の一覧にある版は取得元から消えている。一覧だけの更新 (-Sy) は部分更新になるので、同じ版を Arch の公式保管庫から入れる。
# 署名は pacman が確かめる (SigLevel = Required は URL から入れるときにも効く)
if systemctl is-enabled --quiet grub-btrfsd.service; then
  command -v inotifywait >/dev/null ||
    pacman -U --noconfirm https://archive.archlinux.org/packages/i/inotify-tools/inotify-tools-4.26.291-1-x86_64.pkg.tar.zst ||
    left+=("起動メニュー: inotify-tools を入れられなかった。ネットワークを確かめて、もう一度実行する")
  systemctl restart grub-btrfsd.service
  sleep 2
  systemctl is-active --quiet grub-btrfsd.service || left+=("起動メニュー: grub-btrfsd が動いていない。理由は journalctl -u grub-btrfsd -n 20")
fi

# 本体の時計: Windows と兼用で日本時間のまま持つと、Linux はこの時計を直さない (1 日に約 1.5 秒遅れ、2026-12 に 9 分半)。
# 今の時刻を書き込み、電源を切るときと再起動のときにも書き込む。日本時間か世界標準時かは /etc/adjtime (timedatectl の設定) に従う
install -Dm644 /dev/stdin /etc/systemd/system/hwclock-save.service <<'EOF' || left+=("本体の時計: hwclock-save.service を置けなかった")
[Unit]
Description=今の時刻を本体の時計に書き込む
DefaultDependencies=no
Before=shutdown.target

[Service]
Type=oneshot
ExecStart=/usr/bin/hwclock --systohc
TimeoutStartSec=10

[Install]
WantedBy=poweroff.target reboot.target halt.target
EOF
{ systemctl daemon-reload && systemctl enable hwclock-save.service; } || left+=("本体の時計: 電源を切るときに書き込む設定を有効にできなかった")
before=$(gap)
if [ "$(timedatectl show -p NTPSynchronized --value)" = yes ]; then
  systemctl start hwclock-save.service || left+=("本体の時計: 書き込めなかった。理由は journalctl -u hwclock-save -n 20")
else
  left+=("本体の時計: 今の時刻がネットの時刻に合っていないので書き込まなかった。数分後に、もう一度実行する")
fi
after=$(gap)
[[ $after =~ ^-?[0-2]$ ]] || left+=("本体の時計: 今の時刻と $after 秒ずれている")

echo
echo "結果"
echo "  inotify-tools : $(command -v inotifywait >/dev/null && echo 入っている || echo 入っていない)"
echo "  grub-btrfsd   : $(systemctl is-active --quiet grub-btrfsd.service && echo 動いている || echo 動いていない)"
echo "  本体の時計    : 今の時刻との差 $after 秒 (直す前 $before 秒)"
[ "${#left[@]}" -gt 0 ] || { echo "  残り          : なし"; exit 0; }
printf '  残り          : %s\n' "${left[@]}"
exit 1

#!/bin/sh
# SSH into the running installer (root@<address>), to help when an install gets stuck. Only the key from site.conf
# can log in; it ends when the installer restarts.
set -e
[ -x /usr/sbin/sshd ] || anna-install openssh-server-udeb
mkdir -p /.ssh /run/sshd /etc/ssh
cp /cdrom/tablet/authorized_keys /.ssh/authorized_keys
chmod 700 /.ssh
chmod 600 /.ssh/authorized_keys
chmod 755 /run/sshd
grep -qs '^nogroup:' /etc/group || echo 'nogroup:*:65534:' >> /etc/group
grep -qs '^sshd:' /etc/passwd || echo 'sshd:*:100:65534::/run/sshd:/bin/false' >> /etc/passwd
[ -f /etc/ssh/ssh_host_ed25519_key ] || ssh-keygen -t ed25519 -N '' -f /etc/ssh/ssh_host_ed25519_key -q
printf 'PermitRootLogin prohibit-password\nPasswordAuthentication no\n' > /etc/ssh/sshd_config
/usr/sbin/sshd
logger -t tablet "rescue SSH is on"

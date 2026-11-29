#!/bin/sh
# Makes lipsync.webm, the prop for audio.lag (lipsync.html plays it; issue #65, Micfong's seat):
# 24 s, a ball that bonks on the floor at 2, 4, ... 22 s (the beat tests/audio_lag_check.py av
# measures), hanging at the top for the first and last second so it loops. Needs ffmpeg with
# libvpx and libopus, and the DejaVu fonts. Usage: sh make-lipsync.sh [out.webm]
set -e
out=${1:-lipsync.webm}
font=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
bold=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf
hit="between(t,1.9,22.5)*lt(mod(t,2),0.16)"
height="if(lt(t,1)+gt(t,23),1,abs(sin(PI*t/2)))"
bonk="if($hit,0.7*sin(2*PI*330*mod(t,2))*exp(-22*mod(t,2))+0.25*sin(2*PI*990*mod(t,2))*exp(-40*mod(t,2)),0)"
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "color=c=0x1e2a3a:s=640x360:r=30:d=24" \
  -f lavfi -i "aevalsrc='$bonk|$bonk':s=48000:c=stereo:d=24" \
  -vf "drawbox=x=0:y=300:w=640:h=60:c=0x3b4a5e:t=fill,\
drawbox=x=0:y=300:w=640:h=60:c=0xffd23f:t=fill:enable='$hit',\
drawtext=fontfile=$bold:text='BONK':fontcolor=0xffd23f:fontsize=56:x=420:y=150:enable='$hit',\
drawtext=fontfile=$font:text='●':fontcolor=0xff7a3d:fontsize=110:x=(w-text_w)/2-60:y='300-text_h*0.92-185*$height',\
drawtext=fontfile=$font:text='Lip-sync test\: the ball bonks as it hits the floor':fontcolor=white:fontsize=22:x=(w-text_w)/2:y=318:borderw=2:bordercolor=0x1e2a3a" \
  -c:v libvpx-vp9 -deadline good -crf 45 -b:v 0 -g 60 -row-mt 1 \
  -c:a libopus -b:a 48k "$out"
ls -l "$out"

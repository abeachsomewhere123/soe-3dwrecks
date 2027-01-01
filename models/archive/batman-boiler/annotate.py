import numpy as np, json
from PIL import Image, ImageDraw, ImageFont
b = json.load(open('boiler.json')); a, c, r, tt = np.array(b['a']), np.array(b['c']), b['r'], b['t_top']
F = lambda s, bold=True: ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf' % ('-Bold' if bold else ''), s)
def px_aft(p):   # camera astern looking forward: right = starboard (+across), up = h; scale 14 m over 1200 px
    k = 1200 / 14; return (600 + (p[1] + 1.9) * k, 430 - (p[2] - 1.8) * k)
def px_port(p):  # camera to port looking to starboard: right = +along (aft), scale 16 m
    k = 1200 / 16; return (600 + (p[0] - 31.9) * k, 430 - (p[2] - 1.8) * k)
im = Image.open('r-aft.png').convert('RGB'); d = ImageDraw.Draw(im)
a2 = np.array([0, a[1], a[2]]); a2 /= np.linalg.norm(a2); perp = np.array([0, a2[2], -a2[1]])   # in the across-height plane
for sgn in (-1, 1):
    e0 = c + sgn * r * perp; d.line([px_aft(e0), px_aft(e0 + a2 * (tt + 0.2))], fill=(255, 170, 0), width=6)
e0 = c - r * perp; d.line([px_aft(e0), px_aft(e0 + np.array([0, 0, tt + 0.2]))], fill=(255, 255, 255), width=4)
v1 = px_aft(e0 + np.array([0, 0, tt + 0.2]))
d.text((v1[0] - 120, v1[1] - 4), 'vertical', fill=(255, 255, 255), font=F(26, False))
d.text((px_aft(c + r * perp + a2 * tt)[0] + 20, px_aft(c + r * perp + a2 * tt)[1] - 10), 'leans 17.5°\nto port', fill=(255, 190, 60), font=F(34))
d.text((175, 595), 'PORT', fill=(220, 220, 220), font=F(28)); d.text((860, 595), 'STARBOARD', fill=(220, 220, 220), font=F(28))
im.save('ann-aft.png')
im = Image.open('r-port.png').convert('RGB'); d = ImageDraw.Draw(im)
top_h = 4.61
x0 = px_port(np.array([29.0, 0, 0]))[0] - 40
d.line([(x0, px_port([0, 0, 0])[1]), (x0, px_port([0, 0, top_h])[1])], fill=(255, 170, 0), width=5)
for hh in (0, top_h): y = px_port([0, 0, hh])[1]; d.line([(x0 - 14, y), (x0 + 14, y)], fill=(255, 170, 0), width=5)
d.text((x0 - 250, px_port([0, 0, top_h / 2])[1] + 10), '4.6 m above\nthe seabed', fill=(255, 190, 60), font=F(32))
yb = px_port([0, 0, -0.35])[1]; xa, xb = px_port([c[0] - r, 0, 0])[0], px_port([c[0] + r, 0, 0])[0]
d.line([(xa, yb), (xb, yb)], fill=(255, 255, 255), width=4); d.text(((xa + xb) / 2 - 110, yb + 8), '3.7 m (12 ft) across', fill=(255, 255, 255), font=F(28))
im.save('ann-port.png')
# Instagram 4:5 portrait, 1080 x 1350
W, H = 1080, 1350; s = Image.new('RGB', (W, H), (16, 28, 40)); d = ImageDraw.Draw(s)
d.text((40, 34), 'BATMAN: THE BOILER STANDS ON END', fill=(255, 255, 255), font=F(44))
d.text((40, 96), 'Measured from SOE\u2019s 3D scan at 45 m', fill=(170, 200, 220), font=F(28, False))
y = 150
for f, box, title in (('ann-aft.png', (150, 110, 1050, 640), 'Looking forward from the stern'), ('ann-port.png', (60, 160, 1140, 650), 'From the port side, bow to the left')):
    t = Image.open(f).crop(box); t = t.resize((1000, int(t.height * 1000 / t.width)))
    s.paste(t, (40, y)); d.text((60, y + 14), title, fill=(255, 255, 255), font=F(28)); y += t.height + 16
d.text((40, H - 46), '3dwrecks.southernoceanexploration.com', fill=(170, 200, 220), font=F(24, False))
s.save('/home/user/soe-3dwrecks/reel/out/send/batman-boiler-analysis.jpg', quality=90); print(y)

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

def font(path, size):
    try: return ImageFont.truetype(path, size)
    except OSError: return ImageFont.load_default()

def gradient(size, top, bottom):
    w, h = size
    im = Image.new("RGB", size)
    px = im.load()
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(round(top[i] * (1-t) + bottom[i] * t) for i in range(3))
        for x in range(w): px[x, y] = c
    return im

def main_icon():
    im = gradient((128,128),(12,17,45),(26,37,77))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((3,3,124,124), radius=25, outline=(66,111,186), width=3)
    cells=[(30,27,(72,195,255)),(61,27,(123,107,255)),(30,58,(60,217,180)),(61,58,(255,183,76)),(92,58,(255,104,141))]
    for x,y,c in cells:
        d.rounded_rectangle((x,y,x+25,y+25), radius=5, fill=c, outline=(235,247,255), width=2)
        d.line((x+7,y+5,x+18,y+5), fill=(255,255,255,180), width=2)
    d.rounded_rectangle((29,89,99,111), radius=7, fill=(9,14,32), outline=(90,127,190), width=1)
    d.text((64,100),"AB",font=font(FONT_BOLD,16),fill=(238,247,255),anchor="mm")
    im.save(OUT/"icon0.png", optimize=True)

def hero(size, with_title=True):
    im=gradient(size,(7,11,30),(18,26,62))
    d=ImageDraw.Draw(im)
    w,h=size
    for k in range(6):
        y=int(h*(0.47+k*0.095))
        d.line((0,y,w,y), fill=(28+k*2,42+k*2,83+k*2), width=1)
    for x in range(-h,w,h//3):
        d.line((w//2,h//2,x,h),fill=(20,33,72),width=1)
    palette=[(68,190,255),(105,119,255),(52,205,170),(255,177,70),(255,93,143),(177,115,255)]
    scale=min(w/840,h/500)
    blocks=[(85,115,76,76,0),(180,225,54,54,1),(290,130,62,62,2),(390,245,80,80,3),(520,110,58,58,4),(660,220,72,72,5),(735,100,42,42,0),(570,310,40,40,2)]
    for bx,by,bw,bh,ci in blocks:
        x0=int(bx*scale); y0=int(by*scale); x1=int((bx+bw)*scale); y1=int((by+bh)*scale)
        c=palette[ci]
        d.rounded_rectangle((x0-5,y0-5,x1+5,y1+5),radius=max(5,int(12*scale)),fill=(c[0]//5,c[1]//5,c[2]//4))
        d.rounded_rectangle((x0,y0,x1,y1),radius=max(4,int(9*scale)),fill=c,outline=(240,248,255),width=max(1,int(2*scale)))
        d.line((x0+8*scale,y0+5*scale,x1-8*scale,y0+5*scale),fill=(255,255,255,115),width=max(1,int(2*scale)))
    if with_title:
        title=font(FONT_BOLD,max(24,int(58*scale)))
        sub=font(FONT_REG,max(12,int(20*scale)))
        tx=int(64*scale); ty=int(34*scale)
        d.text((tx+2,ty+3),"ARCADEBLOCK",font=title,fill=(0,0,0,180))
        d.text((tx,ty),"ARCADEBLOCK",font=title,fill=(245,249,255))
        d.text((tx,ty+int(70*scale)),"FOURTEEN GAMES. ONE ARCADE.",font=sub,fill=(133,213,255))
    return im

def main():
    main_icon()
    hero((840,500),True).save(OUT/"bg0.png", optimize=True)
    hero((280,158),False).save(OUT/"startup.png", optimize=True)
    hero((960,544),True).save(OUT/"pic0.png", optimize=True)
    for name in ("icon0.png","bg0.png","pic0.png"):
        p=OUT/name
        Image.open(p).convert("RGB").quantize(colors=256, method=Image.Quantize.MEDIANCUT).save(p, optimize=True)
    xml='''<?xml version="1.0" encoding="utf-8"?>
<livearea style="a1" format-ver="01.00" content-rev="1">
  <livearea-background><image>bg0.png</image></livearea-background>
  <gate><startup-image>startup.png</startup-image></gate>
</livearea>
'''
    (OUT/"template.xml").write_text(xml, encoding="utf-8")

if __name__ == "__main__": main()

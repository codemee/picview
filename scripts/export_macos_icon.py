"""Generate the macOS app icon: artwork on its own Apple-template squircle.

macOS adds a gray backing plate to icons without their own squircle, and shows
full-bleed icons too large. The squircle occupies 824px of the 1024px canvas.
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageChops
ASSETS=Path(__file__).resolve().parents[1]/"src"/"picview"/"assets"
SRC=ASSETS/"picview-icon.png"
OUT=ASSETS/"picview-icon-macos.png"
S=1024; T=824; M=(S-T)//2; SS=4
art=Image.open(SRC).convert("RGBA"); art=art.crop(art.getchannel("A").getbbox())
# superellipse polygon, supersampled
n=5.0; N=T*SS; pts=[]
for i in range(720):
    t=2*math.pi*i/720; c,s=math.cos(t),math.sin(t)
    x=math.copysign(abs(c)**(2/n),c); y=math.copysign(abs(s)**(2/n),s)
    pts.append(((x+1)/2*(N-1),(y+1)/2*(N-1)))
mk=Image.new("L",(N,N),0); ImageDraw.Draw(mk).polygon(pts,fill=255)
mask=mk.resize((T,T),Image.LANCZOS)
top,bot=(250,252,254),(214,224,234)
bg=Image.new("RGBA",(T,T))
d=ImageDraw.Draw(bg)
for yy in range(T):
    k=yy/(T-1); d.line([(0,yy),(T,yy)],fill=tuple(round(top[i]*(1-k)+bot[i]*k) for i in range(3))+(255,))
bg.putalpha(mask)
canvas=Image.new("RGBA",(S,S),(0,0,0,0))
sh=Image.new("RGBA",(S,S),(0,0,0,0)); blk=Image.new("RGBA",(T,T),(0,0,0,0)); blk.putalpha(mask.point(lambda a:a*70//255))
sh.paste(blk,(M,M+10),blk); sh=sh.filter(ImageFilter.GaussianBlur(14)); canvas=Image.alpha_composite(canvas,sh)
canvas.alpha_composite(bg,(M,M))
gl=int(T*0.74); r=gl/max(art.size); art=art.resize((round(art.width*r),round(art.height*r)),Image.LANCZOS)
canvas.alpha_composite(art,((S-art.width)//2,(S-art.height)//2+6))
canvas.save(OUT)

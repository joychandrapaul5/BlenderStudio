import re, json, subprocess, sys
audio=sys.argv[1]; out=sys.argv[2]
dur=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",audio]))
log=subprocess.run(["ffmpeg","-i",audio,"-af","silencedetect=noise=-35dB:d=0.25","-f","null","-"],capture_output=True,text=True).stderr
st=[float(x) for x in re.findall(r"silence_start: ([\d.]+)",log)]
en=[float(x) for x in re.findall(r"silence_end: ([\d.]+)",log)]
gaps=[(s,e) for s,e in zip(st,en)]
# lines (caption units) with shot ids
lines=[
(1,"What if you woke up tonight and could hear everyone's thoughts?"),
(1,"It's 2:47 a.m."),(2,"Leo opens his eyes."),(2,"The apartment is silent."),(3,"But his head is not."),
(4,"Through the wall, his neighbor thinks:"),(4,"I forgot to lock the door."),
(5,"Upstairs, a woman is thinking:"),(5,"Please don't leave me."),
(6,"Below, a man is counting money he shouldn't have."),
(7,"Leo covers his ears."),(7,"It doesn't help."),(7,"The voices are inside him."),
(8,"He runs into the hallway."),(9,"Behind every door, a new secret."),
(9,"I'm so tired of pretending."),(9,"I know what he did."),(9,"Nobody will ever find out."),
(10,"Hundreds of minds."),(10,"Whispering."),(10,"Overlapping."),(10,"Louder and louder."),
(11,"Then, suddenly, everything stops."),
(12,"For the first time all night, Leo can breathe."),(12,"Maybe it's over."),
(13,"But one voice is left."),(13,"Calm."),(13,"Close."),(13,"Right outside his door."),
(13,"It thinks:"),(13,"He can hear me now."),
(14,"Leo freezes."),(14,"The handle slowly turns."),(14,"He whispers:"),(14,"Who's there?"),
(15,"And the voice smiles:"),(15,"Finally."),(15,"Someone who listens."),
]
lines=[((2 if s==3 else s-1 if s>3 else s),t) for s,t in lines]
w=[len(re.sub(r"\W","",t))+3 for _,t in lines]   # chars + small pause weight
speech_start,speech_end=0.15,dur-0.15
tot=sum(w); t=speech_start; b=[]
for x in w: b.append(t); t+=x/tot*(speech_end-speech_start)
b.append(speech_end)
mids=[(s+e)/2 for s,e in gaps]
snapped=[b[0]]
for x in b[1:-1]:
    c=min(mids,key=lambda m:abs(m-x)) if mids else x
    snapped.append(c if abs(c-x)<0.9 and c>snapped[-1]+0.3 else x)
snapped.append(b[-1])
res=[]
for i,(shot,txt) in enumerate(lines):
    s,e=snapped[i],snapped[i+1]
    res.append({"shot":shot,"text":txt,"start":round(s,2),"end":round(e-0.05,2)})
words=[]
for r in res:
    ws=r["text"].split(); L=[len(x)+1 for x in ws]; tt=sum(L); c=r["start"]
    for x,l in zip(ws,L):
        d=l/tt*(r["end"]-r["start"]); words.append({"w":x,"start":round(c,2),"end":round(c+d,2)}); c+=d
json.dump({"duration":dur,"lines":res,"words":words},open(out,"w"),indent=1)
def ts(x): h=int(x//3600);m=int(x%3600//60);s=x%60;return f"{h:02}:{m:02}:{int(s):02},{int(round((s%1)*1000)):03}"
with open(out.replace(".json",".srt"),"w") as f:
    for i,r in enumerate(res,1): f.write(f"{i}\n{ts(r['start'])} --> {ts(r['end'])}\n{r['text']}\n\n")
shots={}
for r in res: shots.setdefault(r["shot"],[r["start"],r["end"]])[1]=r["end"]
print("shot start end dur")
for k,(s,e) in sorted(shots.items()): print(k,round(s,1),round(e,1),round(e-s,1))

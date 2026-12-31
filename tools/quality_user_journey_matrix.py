"""Real offline user journeys for every registered ds command and compare.

Default: use the selected installed Python from a temporary directory, with no
checkout PYTHONPATH. --source is an explicitly labelled developer-only mode.
No network, images or model calls; outputs are disposable synthetic fixtures.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DISCOVERY = """
import argparse,json,ds
from ds.cli import _make_parser
def subs(p):
    return {name:subs(child) for a in p._actions
            if isinstance(a,argparse._SubParsersAction)
            for name,child in a.choices.items()}
print(json.dumps({'module':ds.__file__,'commands':subs(_make_parser())}))
"""
METHOD = "atl-04-05aa77ec19ba"
THIRDS = "atl-04-cf9e3946d821"
PARAMS = {"line_feature":"便利店门框的霓虹边线", "edge_start":"左下边缘",
          "destination":"人物全身", "intensity":"边缘清楚但不比主体亮"}


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def at(value, *keys):
    for key in keys:
        value = value[key]
    return value


def field(value, status="specified", **extras):
    return {"value": value, "status": status, **extras}


def scene_ok(value):
    return value["schema_version"] == 1 and isinstance(value["fields"], dict) and bool(value["goal"])


def contains_id(value, ident):
    return any(isinstance(v, dict) and v.get("id") == ident for v in value)


def error_code(value, code):
    return value.get("error", {}).get("code") == code or any(
        row.get("code") == code for row in value.get("issues", []))


def leaves(tree, prefix=()):
    for name, children in tree.items():
        yield from leaves(children, (*prefix,name)) if children else [(*prefix,name)]


class Matrix:
    def __init__(self, python, root, tmp, source=False, timeout=120):
        self.python, self.root, self.tmp, self.timeout = python, root, tmp, timeout
        self.env = dict(os.environ)
        self.env.pop("PYTHONPATH", None)
        self.env.pop("DS_CATALOG", None)
        # Do not let user-level modules or a project catalogue contaminate the run.
        self.env["PYTHONNOUSERSITE"] = "1"
        self.env["PYTHONDONTWRITEBYTECODE"] = "1"
        if source:
            self.env["PYTHONPATH"] = str(root)
        self.source = source
        self.rows = []
        self.notes = []
        p = self.proc(["-c",DISCOVERY])
        require(p.returncode==0, p.stderr)
        inventory = json.loads(p.stdout)
        self.module = inventory["module"]
        if not source:
            require(not Path(self.module).resolve().is_relative_to(root.resolve()),
                    "installed mode imported checkout; install a wheel in the selected Python or use --source")
        self.tree = inventory["commands"]
        self.expected = {"ds " + " ".join(x) for x in leaves(self.tree)}
        # compare owns a separate argparse parser; discover its actual subcommands.
        p = self.proc(["-m","ds.compare","--help"])
        require(p.returncode == 0, p.stderr)
        match = re.search(r"\{([a-z][a-z,-]+)\}",p.stdout)
        require(match is not None,"cannot discover compare actions")
        self.compare_actions = match.group(1).split(",")
        self.expected |= {"ds.compare "+action for action in self.compare_actions}

    def proc(self,args):
        return subprocess.run([self.python,*map(str,args)],cwd=self.tmp,env=self.env,
                              capture_output=True,text=True,encoding="utf-8",timeout=self.timeout)

    def repo(self,path):
        return self.root/path

    def read(self,path):
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def put(self,name,value):
        path=self.tmp/name
        path.write_text(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8")
        return path

    def fixture(self,name):
        return self.read(self.repo(name))

    def key(self,module,args):
        if module=="ds.compare":
            return module+" "+str(args[0])
        top=str(args[0]); children=self.tree.get(top,{})
        if children and len(args)>1 and str(args[1]) in children:
            return "ds "+top+" "+str(args[1])
        return "ds "+top

    def step(self,name,args,check,*,code=0,module="ds",save=None):
        """An actual CLI invocation; only exit+semantic assertion passes count."""
        args=list(map(str,args))
        key=self.key(module,args)
        row={"journey_step":name,"entry":key,"argv":[module,*args,"--json"],
             "expected_exit":code,"kind":"positive" if code==0 else "error_path"}
        started=time.monotonic()
        value=None
        try:
            p=self.proc(["-m",module,*args,"--json"])
            row["actual_exit"]=p.returncode
            value=json.loads(p.stdout)
            require(p.returncode==code,f"exit {p.returncode}, expected {code}; {str(value)[:1100]}")
            require(bool(check(value)),"semantic assertion failed; output: "+str(value)[:1100])
            row["passed"]=True
            if save is not None:self.put(save,value)
        except (AssertionError,ValueError,KeyError,IndexError,TypeError,OSError,subprocess.TimeoutExpired) as exc:
            row["passed"]=False;row["failure"]=str(exc)[:1800]
            if 'p' in locals():
                row["stderr"]=p.stderr[-1000:]
        row["seconds"]=round(time.monotonic()-started,3)
        self.rows.append(row)
        print(("PASS " if row["passed"] else "FAIL ")+key+" / "+name,file=sys.stderr,flush=True)
        return value if row["passed"] else None

    def group(self,name,func):
        try:func()
        except (AssertionError,ValueError,KeyError,IndexError,TypeError,OSError,AttributeError) as exc:
            self.rows.append({"journey_step":name,"entry":None,"passed":False,
                              "failure":"fixture/dependency blocked: "+str(exc)[:1500]})
            print("BLOCKED "+name+": "+str(exc),file=sys.stderr,flush=True)

    def inventory(self):
        r=self.repo
        self.step("actual onboarding brief",["start","--example","brief"],lambda v:bool(v.get("goal")) and "profile" in v,save="brief.json")
        self.step("literal discovery",["discover","引导线","--kind","method"],lambda v:contains_id(v["results"],METHOD))
        self.step("direction writes expose scope",["directions","--writes"],lambda v: "natural-snapshot" in str(v) and "writes" in str(v))
        self.step("actual asset default listing",["assets","--query","背光"],lambda v:bool(v))
        self.step("asset listing",["assets","list","--query","蓝"],lambda v:isinstance(v,list) and len(v)>0)
        self.step("asset dimensions",["assets","coverage","--summary"],lambda v: "dimension" in str(v) and "hair" in str(v))
        self.step("asset exact registered id",["assets","show","mood-monumental"],lambda v:v["id"]=="mood-monumental" and "target" in v)
        self.step("asset schema",["assets","schema"],lambda v: "dimension" in str(v) and "发型" in str(v))
        colors=self.tmp/"colors.tsv";colors.write_text("C990\t测试色阶\t用于抽象背景\t#aBcDeF #123456\t测试浅色 测试暗色\n",encoding="utf-8")
        self.step("synthetic local atlas",["assets","import-atlas","--colors",colors],
                  lambda v:v["assets"][0]["id"]=="atlas-c990" and v["assets"][0]["value"]["色值"]==["#aBcDeF","#123456"])
        # A deliberately synthetic bundled skill, never a private/external atlas.
        z=self.tmp/"skill.zip"
        with zipfile.ZipFile(z,"w") as archive:
            for path in sorted(r("examples/synthetic-skill").rglob("*")):
                if path.is_file(): archive.write(path,path.relative_to(r("examples")))
        self.step("local source import",["import-skill",z,"--out",self.tmp/"catalog"],
                  lambda v:(self.tmp/"catalog"/v["catalog_path"]).is_file() and v["counts"]["entries"]==2)
        result=self.step("imported source search",["search","背光","--catalog",self.tmp/"catalog"],
                         lambda v:v[0]["name"]=="背光分层")
        if result:self.step("source show",["show",result[0]["id"],"--catalog",self.tmp/"catalog"],lambda v:v["id"]==result[0]["id"])
        cards=self.step("visual cards",["visual-cards"],lambda v:bool(v) and "id" in str(v))
        if isinstance(cards,list) and cards:self.step("visual card detail",["visual-cards",cards[0]["id"]],lambda v:v["id"]==cards[0]["id"])
        self.step("schema index",["schema","--summary"],lambda v:"aspect_ratio" in str(v) and "production" in str(v))
        self.step("method catalog",["method","list","--query","三分"],lambda v:contains_id(v,THIRDS))
        self.step("method coverage",["method","coverage","--summary"],lambda v:"composition" in str(v) and "primary_rules" in str(v))
        self.step("method parameter schema",["method","schema",METHOD],lambda v:v["id"]==METHOD and "line_feature" in str(v))
        self.step("render exact parameters",["method","render",METHOD,"--params",self.put("line-params.json",PARAMS)],
                  lambda v:v["id"]==METHOD and v["parameters"]==PARAMS and PARAMS["line_feature"] in v["instruction"])
        self.step("resolution presets",["resolutions","--ratio","9:16"],lambda v:[x["resolution_preset"] for x in v]==["2k","4k","8k"] and all(x["available"] and x["width_px"]*16==x["height_px"]*9 for x in v))

    def core(self):
        # Real conditional recommendation -> refusal -> actual author binding,
        # not inventing visibility from the free text.
        report=self.tmp/"create.json"; source=self.tmp/"chosen.json"
        self.step("natural create saved candidates",["create","雨夜便利店，一个女生撑透明伞回头，霓虹反光，9:16","--count","5","--out",report],
                  lambda v:len(v["options"])==5 and report.exists())
        self.step("empty export must not become preview",["create","女生在花园","--out",""],
                  lambda v:error_code(v,"output_path") and "prompt" not in v,code=2)
        chosen=self.step("choose centered candidate",["choose",report,"--number","1","--out",source],
                         lambda v:scene_ok(v) and at(v,"fields","aspect_ratio","value")=="9:16" and source.exists())
        conditional=self.tmp/"conditional.json"
        self.step("conditional atlas recommendation",["recommend",source,"--query","引导线","--atlas","--out",conditional],
                  lambda v:v["results"][0]["status"]=="conditional" and conditional.exists())
        self.step("conditional choose explains binding",["choose",conditional,"--id",METHOD,"--scene",source],
                  lambda v:error_code(v,"recommendation_not_ready") and "--params" in v["error"]["next_command"],code=2)
        if chosen is not None:
            layout=deepcopy(chosen["fields"]["layout"]["value"])
            layout["anchors"].append({"id":"doorline","label":PARAMS["line_feature"],"role":"引导线","layer":"foreground","box":[.04,.35,.1,.55]})
            self.step("declare actual carrier",["revise",source,"--changes",self.put("carrier.json",{"layout":layout})],
                      lambda v:scene_ok(v) and any(a["id"]=="doorline" for a in v["fields"]["layout"]["value"]["anchors"]),save="declared.json")
        bound=self.tmp/"bound.json"; final=self.tmp/"bound-scene.json"
        self.step("real conditional binding ready",["recommend",self.tmp/"declared.json","--method",METHOD,"--params",self.put("bound-params.json",PARAMS),"--atlas","--out",bound],
                  lambda v:v["results"][0]["replay_ready"] and bound.exists())
        self.step("consume actual ready recommendation",["choose",bound,"--number","1","--scene",self.tmp/"declared.json","--out",final],
                  lambda v:scene_ok(v) and PARAMS["line_feature"] in str(v["fields"]["composition"]["value"]) and final.exists())
        self.step("changed source invalidates recommendation",["choose",bound,"--number","1","--scene",source],
                  lambda v:error_code(v,"recommendation_stale"),code=2)
        self.step("strict compact handoff",["compile",final,"--delivery","--require-coordination","--prompt-style","compact","--handoff"],
                  lambda v:v["ok"] and v["status"]=="admitted" and v["policy"]["delivery"] and all(t in v["prompt"] for t in ("透明伞","回头",PARAMS["line_feature"])) and not v["backend_called"])
        review=self.step("visible frame review",["frame-review",final],
                         lambda v:v["spec_ready"] and bool(v["requirements"]) and not v.get("pixel_analysis",False))
        if review:
            unknown={"plan_id":review["plan_id"],"items":[{"id":review["requirements"][0]["id"],"state":"unknown"}]}
            self.step("no fabricated image observation",["frame-review",final,"--observed",self.put("unknown-observations.json",unknown)],
                      lambda v:v["status"]=="incomplete" and not v["ready"] and not v["production_ready"]
                      and v["assessment"]["actual_image_quality"]=="not_inspected",code=2)
        # Unfamiliar author content must not require a vocabulary match.
        raw = self.step("open author prose",[ "create","女生在海边，嘴角凝住","--scene-only"],
                        lambda v:scene_ok(v) and not v.get("provenance",{}).get("intent_review"),save="raw-prose.json")
        self.step("open prose strict delivery",["compile",self.tmp/"raw-prose.json","--delivery","--handoff"],
                  lambda v:v["ok"] and "嘴角凝住" in v["prompt"])
        if raw:
            # A separately requested author review is still a real transaction.
            pending=deepcopy(raw)
            pending.setdefault("provenance",{})["intent_review"]={
                "goal":pending["goal"],"questions":["作者要求复核原文。"],"state":"pending"}
            self.put("pending.json",pending)
        self.step("pending strict delivery blocked",["compile",self.tmp/"pending.json","--delivery","--handoff"],
                  lambda v:error_code(v,"INTENT_CONFIRMATION_REQUIRED") and v["prompt"] is None,code=2)
        self.step("explicit accept prose",["confirm-intent",self.tmp/"pending.json","--accept-prose"],
                  lambda v:at(v,"provenance","intent_review","state")=="accepted",save="accepted.json")
        self.step("confirmed soft prose admitted",["compile",self.tmp/"accepted.json","--delivery","--handoff"],
                  lambda v:v["ok"] and "嘴角凝住" in v["prompt"])
        legacy=self.repo("tests/fixtures/intent/legacy-accepted-hard-conflict.json")
        if legacy.exists():
            self.step("legacy accepted hard conflict cannot deliver",["compile",legacy,"--delivery","--handoff"],
                      lambda v:error_code(v,"INTENT_HARD_CONFLICT") and v["prompt"] is None,code=2)
        else:
            # The original generated fixture lands with R2c. Do not claim
            # that a missing historical artifact was exercised.
            self.notes.append("Legacy hard-conflict fixture absent on this earlier source snapshot.")
        self.step("independent shot option selection",["shot-options",self.repo("docs/bridge-shot-brief.json"),"--select","graphic-high-chroma/wide-left"],
                  lambda v:scene_ok(v) and "layout" in v["fields"])
        self.step("fresh isometric direction",["create","女生在海边","--direction","isometric-diorama","--scene-only"],
                  lambda v:at(v,"fields","focus","source")=="direction:isometric-diorama",save="iso.json")
        self.step("retire previous direction explicitly",["switch-direction",self.tmp/"iso.json","--direction","natural-snapshot"],
                  lambda v:"focus" in v["retired"] and "focus" not in v["scene"]["fields"])

    def editing(self):
        r=self.repo; one=r("examples/00-portrait-single.json"); pair=r("examples/01-portrait.json")
        self.step("draft production brief",["draft",r("examples/10-coherent-portrait-brief.json"),"--scene-only"],scene_ok,save="draft.json")
        self.step("intent plan source preservation",["plan",r("examples/intent-planner/stair-request.json")],
                  lambda v:v["candidates"][0]["id"]=="literal" and not v["applied"],save="plan.json")
        p=self.tmp/"plan.json"
        self.step("apply exact selected plan",["apply-plan",p,"--candidate","literal"],
                  lambda v:scene_ok(v) and v==self.read(p)["candidates"][0]["scene"])
        self.step("strict validator",["validate",one,"--strict","--delivery","--require-coordination"],lambda v:v["ok"] and v["coordination_status"]=="ready")
        self.step("deterministic variation",["variants",pair,"--options",r("examples/04-series-options.json"),"--count","4","--seed","42","--report"],
                  lambda v:v["ok"] and len(v["variants"])==4 and len({json.dumps(x,sort_keys=True) for x in v["variants"]})==4)
        self.step("precise field revision",["revise",pair,"--changes",r("examples/05-expression-change.json")],
                  lambda v:scene_ok(v) and all(v["fields"][k]["value"]==x for k,x in self.fixture("examples/05-expression-change.json").items()),save="revised.json")
        self.step("diff real revision",["diff",pair,self.tmp/"revised.json"],lambda v:isinstance(v,list) and bool(v) and all("path" in x for x in v))
        self.step("merge existing overlay",["merge",pair,r("examples/06-light-overlay.json")],
                  lambda v:scene_ok(v) and v["goal"]==self.read(pair)["goal"])
        locked=deepcopy(self.read(one));locked["fields"]["camera.angle"]["locked"]=True
        self.step("locked edit refused",["revise",self.put("locked.json",locked),"--changes",self.put("angle.json",{"camera.angle":"轻微俯拍"})],
                  lambda v:error_code(v,"locked_field") and "fields" not in v,code=2)
        self.step("independent authored round",["round",one,"--goal","窗边另一次独立阅读肖像","--lock","style"],
                  lambda v:bool(v["scene"]["fields"]["style"]["locked"]) if "scene" in v else v["fields"]["style"]["locked"])
        req=self.step("relocation decision inventory",["relocate",one],
                      lambda v:bool(v["required"]) and any(x["path"]=="light" for x in v["required"]))
        if req:
            changes={"composition":"人物偏右，左侧给潮线留出空间","framing":"竖幅单人半身，清楚显示一只近侧眼",
                     "palette":"蓝灰海水与暖沙","light":"阴天下的漫射天光","material":"棉布、湿沙",
                     "texture":"棉布细纹及潮水退去后的沙纹","subjects.a.pose":"身体侧向水线，双手自然放下",
                     "subjects.a.expression":"眉眼舒展，安静观察","subjects.a.gaze":"望向退潮水线"}
            decisions={x["path"]:"keep" for x in req["required"]};decisions.update({k:{"replace":v} for k,v in changes.items()})
            relocation={"goal":"由人物的视线引向潮线","scene":"空旷的海滩，前方是退潮水线","decisions":decisions}
            self.step("relocation applied",["relocate",one,"--plan",self.put("relocation.json",relocation)],
                      lambda v:scene_ok(v) and "海滩" in v["fields"]["scene"]["value"] and v["fields"]["subjects.a.clothing"]==self.read(one)["fields"]["subjects.a.clothing"])
        self.step("reframe actual geometry",["reframe",r("examples/07-layout.json"),"--ratio","4:5","--plan"],
                  lambda v:at(v,"scene","fields","aspect_ratio","value")=="4:5" and v["scene"]["fields"]["layout"]!=self.fixture("examples/07-layout.json")["fields"]["layout"])
        self.step("layout actual anchors",["layout-map",r("examples/07-layout.json")],
                  lambda v:len(v["regions"])==len(at(self.fixture("examples/07-layout.json"),"fields","layout","value","anchors")))
        self.step("camera optical report",["camera-report",r("examples/09-camera-light.json")],lambda v:v["ok"] and v["focal_length_mm"]>0 and bool(v["fov_deg"]))
        self.step("lighting rig report",["lighting-report",r("examples/09-camera-light.json")],lambda v:bool(v["rig"]) and "visual" in v and "settings" in v)
        self.step("coordination check",["coordination",one],lambda v:v["ok"])
        self.step("manifest independent still",["manifest",one],lambda v:bool(v) and "delivery" in v)
        pre=deepcopy(self.read(one));pre["production"]={"delivery":{"count":1,"independent":True,"width_px":800,"height_px":1000}}
        profile={"name":"synthetic offline backend","evidence":"declared","sizes":[{"width_px":800,"height_px":1000}]}
        self.step("offline backend exact size",["preflight",self.put("preflight-scene.json",pre),"--backend",self.put("backend.json",profile)],
                  lambda v:v["ok"] and v["scope"]=="offline_metadata" and not v["automatic_resize"] and v["expected_size"]=={"width_px":800,"height_px":1000})
        handoff=self.tmp/"preflight-handoff.json"
        self.step("strict single-frame backend handoff",["compile",self.tmp/"preflight-scene.json","--backend",self.tmp/"backend.json","--out",handoff],
                  lambda v:v["prompt_scope"]=="delivery_admitted" and bool(v["backend_profile_sha256"]) and handoff.exists())
        self.step("missing original profile stays unverified",["frame-review",self.tmp/"preflight-scene.json","--handoff",handoff],
                  lambda v:not v["spec_ready"] and not v["handoff_admission"]["preflight_replayed"])
        self.step("original profile replays preflight offline",["frame-review",self.tmp/"preflight-scene.json","--handoff",handoff,"--backend",self.tmp/"backend.json"],
                  lambda v:v["spec_ready"] and v["handoff_admission"]["preflight_replayed"] and not v["backend_called"] and not v["media_read"])
        changed_profile={**profile,"sizes":[*profile["sizes"],{"width_px":900,"height_px":1200}]}
        self.step("different backend profile rejected",["frame-review",self.tmp/"preflight-scene.json","--handoff",handoff,"--backend",self.put("changed-backend.json",changed_profile)],
                  lambda v:error_code(v,"FRAME_REVIEW_HANDOFF_BACKEND_MISMATCH"),code=2)

    def catalogs(self):
        r=self.repo;one=r("examples/00-portrait-single.json")
        self.step("explicit asset handoff applied",["assets","compose",r("examples/portrait-presets/02-handoff-base.json"),"--selections",r("examples/portrait-presets/03-handoff-bindings.json")],
                  lambda v:at(v,"fields","interaction","value","participants")==["a","b"])
        self.step("independent camera asset applied",["assets","apply",r("examples/portrait-presets/01-single-base.json"),"angle-selfie-direct-front","--subject","a"],
                  lambda v:at(v,"fields","camera.angle","source")=="asset:angle-selfie-direct-front")
        self.step("asset composition applied",["assets","compose",r("examples/portrait-presets/01-single-base.json"),"--selections",r("examples/portrait-presets/04-direct-selection.json")],
                  lambda v:at(v,"fields","camera.angle","source")=="asset:angle-selfie-direct-front")
        self.step("method apply exact recipe",["method","apply",one,THIRDS,"--append"],lambda v:"method:"+THIRDS in v["fields"]["composition"]["source"],save="method-applied.json")
        self.step("registered append retry idempotent",["method","apply",self.tmp/"method-applied.json",THIRDS,"--append"],lambda v:v==self.read(self.tmp/"method-applied.json"))
        sel={"selections":[{"id":THIRDS},{"id":"atl-05-64180b8145da"}]}
        self.step("method atomic compose",["method","compose",one,"--selections",self.put("methods.json",sel)],
                  lambda v:scene_ok(v) and v["fields"]["composition"]["source"]=="method:"+THIRDS and v["fields"]["light"]["source"]=="method:atl-05-64180b8145da")
        self.step("template list",["template","list","--query","螺旋楼梯"],lambda v:bool(v) and "stair" in str(v))
        self.step("template schema",["template","show","inside-container-viewpoint"],lambda v:v["id"]=="inside-container-viewpoint")
        source=r("examples/single-frame/occlusion-container-scene.json");params=r("examples/single-frame/occlusion-container-params.json")
        preview=self.step("template preview",["template","preview",source,"inside-container-viewpoint","--params",params],
                          lambda v:v["template"]=="inside-container-viewpoint" and scene_ok(v["scene"]))
        self.step("template apply matches preview",["template","apply",source,"inside-container-viewpoint","--params",params],
                  lambda v:preview is not None and v==preview["scene"])
        self.step("composition schema",["composition-plan","schema"],lambda v:"layers" in str(v))
        composition=r("examples/16-layered-composition-scene.json");plan=r("examples/17-layered-composition-plan.json")
        self.step("composition preview requires movement",["composition-plan","preview",composition,"--plan",plan,"--summary"],
                  lambda v:"tpl-stair-person" in v["required_moves"])
        self.step("explicit layer movement",["composition-plan","apply",composition,"--plan",plan,"--move","tpl-stair-person"],
                  lambda v:scene_ok(v) and len(at(v,"fields","composition","value","plan","layers"))==2)
        self.step("art plan synthetic lighthouse",["art-plan",r("examples/15-lighthouse-art-plan.json")],
                  lambda v:bool(v) and "lighthouse" in str(v))
        route="single-portrait-visible-action"
        self.step("route catalog",["route","list","--profile","portrait"],lambda v:contains_id(v["routes"],route))
        self.step("route details",["route","show",route],lambda v:bool(v["branches"]))
        txt=lambda value:{"text":value,"confirmed":True}
        bindings={"actor":{"ref":"subject:a"},"subject_line":"右侧纵向三分线","minor_clue":txt("浅木桌和窗框"),
                  "priority":txt("近侧眼"),"secondary":txt("扶书页的手"),"distractor":txt("远侧窗框亮边")}
        route_report=self.step("route ready witness",["route","recommend",one,"--route",route,"--bindings",self.put("route.json",{"bindings":bindings})],
                               lambda v:v["status"]=="ready" and not v["applied"] and bool(v["recommended"]["selection"]))
        if route_report:self.step("replay route witness",["method","compose",one,"--selections",self.put("route-witness.json",route_report["recommended"]["selection"])],scene_ok)
        preset="soft-side-light"
        self.step("style catalog",["style-preset","list"],lambda v:preset in str(v))
        self.step("style details",["style-preset","show",preset],lambda v:v["id"]==preset and bool(v["fields"]))
        self.step("style natural brief apply",["style-preset","apply","--brief","女生在车站蹲身系鞋带","--preset",preset],
                  lambda v:v["status"]=="applied_spec" and scene_ok(v["scene"]) and bool(v["prompt"]) and v["actual_image"]=="not_inspected",save="style-result.json")
        if (self.tmp/"style-result.json").exists():
            old=self.read(self.tmp/"style-result.json")
            self.step("style retry",["style-preset","apply",self.put("style-scene.json",old["scene"]),"--preset",preset],
                      lambda v:v["scene"]==old["scene"] and v["prompt"]==old["prompt"])
        self.step("wardrobe catalog",["wardrobe","list","--query","灯芯绒"],lambda v:contains_id(v,"fabric-corduroy"))
        self.step("wardrobe schema",["wardrobe","schema"],lambda v:"both_ears" in v["locations"])
        self.step("wardrobe recommendation",["wardrobe","recommend",one],lambda v:v["status"]=="preserved" and not v["applied"] and v["actual_image"]=="not_inspected" and any(x["code"]=="WARDROBE_EXISTING_CLOTHING" for x in v["reasons"]))
        undecided=deepcopy(self.read(one))
        undecided["goal"]="单人场景肖像"
        undecided["fields"]["scene"]=field("夏季室外天台，原有矮墙")
        undecided["fields"]["framing"]=field("全身")
        undecided["fields"]["subjects.a.pose"]=field("自然站姿")
        undecided["fields"]["subjects.a.action"]=field("站立")
        undecided["fields"]["weather"]=field("小雨")
        undecided["fields"].pop("subjects.a.clothing")
        self.step("wardrobe contextual candidate when clothing omitted",["wardrobe","recommend",self.put("wardrobe-undecided.json",undecided)],
                  lambda v:v["status"]=="ready" and v["family"]=="rain" and len(v["candidates"])>=2 and not v["applied"])
        base=deepcopy(self.read(one));base["production"]={"look":{"palette":{"blue":{"color":"雾蓝","role":"dominant"}}}}
        # Unlocked real wardrobe item, then explicit existing property replace.
        request={"subject":"a","items":[{"id":"watch","kind":"accessory","location":"left_wrist","options":["ornament-watch"]}]}
        ward=self.put("wardrobe-base.json",base);wr=self.put("wardrobe.json",request)
        first=self.step("wardrobe preview new item",["wardrobe","preview",ward,"--plan",wr],
                        lambda v:v["ok"] and not v["needs_confirmation"] and bool(v["changes"]))
        self.step("wardrobe apply new item",["wardrobe","apply",ward,"--plan",wr],lambda v:first is not None and v==first["scene"],save="dressed.json")
        change=self.put("wardrobe-change.json",{"subject":"a","items":[{"id":"watch","kind":"accessory","location":"right_wrist"}]})
        self.step("wardrobe replacement preview",["wardrobe","preview",self.tmp/"dressed.json","--plan",change],
                  lambda v:v["needs_confirmation"] and bool(v["conflicts"]),save="wardrobe-review.json")
        self.step("wardrobe explicit confirmation",["wardrobe","apply",self.tmp/"dressed.json","--plan",change,"--confirm",self.tmp/"wardrobe-review.json"],
                  lambda v:v==self.read(self.tmp/"wardrobe-review.json")["scene"])
        self.step("frame recipe list",["frame-recipe","list"],lambda v:contains_id(v,"depth-focus"))
        self.step("frame recipe concrete schema",["frame-recipe","show","depth-focus"],lambda v:v["scope"]=="single_frame")
        # A synthetic two-plane fixture with actual declared prop and actor anchors.
        f=deepcopy(self.read(one));f["goal"]="同一时刻的独立画面，人物和道具不移动"
        f["fields"]["scene"]=field("门廊与旧木桌")
        f["fields"]["focus"]=field(None,"unknown")
        f["production"]={"blocking":{"actors":{},"objects":{"token":{"kind":"prop","label":"蜡封信封"}}},
                         "capture":{"motion_intent":"still"}, "cast":{"a":{"id":"person-a","revision":1,"label":"旅人"}}}
        f["fields"]["subjects.a.pose"]=field({"position":"门边","stance":"站立不移动"})
        f["fields"]["subjects.a.gaze"]=field({"target":"offscreen:left"})
        f["fields"]["layout"]=field({"anchors":[
            {"id":"near","label":"前景道具","role":"道具","box":[.1,.6,.3,.2],"layer":"foreground","keep":True},
            {"id":"far","label":"后景人物","role":"人物","box":[.55,.2,.25,.65],"layer":"background","subject":"a","keep":True}],
            "controls":{"bindings":{"near":"object:token","far":"subject:a"}}})
        f["fields"]["framing"]=field({"description":"道具与人物完整入画","visible":["anchor:near","anchor:far"]})
        ff=self.put("frame-base.json",f);fp=self.put("frame-params.json",{"actor":"a","prop":"token","prop_anchor":"near","actor_anchor":"far","target":"prop"})
        preview=self.step("frame recipe preview explicit focus",["frame-recipe","preview",ff,"depth-focus","--params",fp],
                          lambda v:v["focus_target"]["binding"]=="object:token" and not "shots" in v)
        self.step("frame recipe apply preview identity",["frame-recipe","apply",ff,"depth-focus","--params",fp],
                  lambda v:preview is not None and v==preview["scene"])

    def series_compare(self):
        r=self.repo;one=r("examples/00-portrait-single.json")
        self.step("six independent light study shots",["light-study",one],
                  lambda v:len(v["shots"])==6 and v["budget"]["actual_generated_images"]==0)
        # Documented six-shot teaching case; delivered by explicit purpose
        # acknowledgement in the corrected source fixture. Old snapshots
        # may legitimately fail this assertion and remain recorded as errors.
        self.step("six authored series delivery",["series-plan",r("docs/lighthouse-series-base.json"),"--beats",r("docs/lighthouse-series-beats.json"),"--delivery"],
                  lambda v:len(v["shots"])==6 and v["policy"]["delivery"] and v["audit"]["ok"],save="series.json")
        # Independent positive packet keeps the audit/review entry exercised
        # even when the teaching fixture is a known old-snapshot failure.
        source_spec=self.read(one)
        single_beats=self.put("single-beats.json",{"beats":[{"id":"single","purpose":source_spec["goal"],"changes":{}}]})
        self.step("independent series packet",["series-plan",one,"--beats",single_beats,"--delivery"],
                  lambda v:len(v["shots"])==1 and v["policy"]["delivery"] and v["audit"]["ok"],save="single-series.json")
        self.step("series audit independent replay",["audit-series",self.tmp/"single-series.json"],
                  lambda v:v["ok"] and v["summary"]["frames"]==1)
        self.step("series review offline replay",["series-review",self.tmp/"single-series.json"],
                  lambda v:v["admission_status"]=="delivery_admitted" and v["audit_replay"]["complete"] and not v["media_read"] and len(v["shots"])==1)
        if (self.tmp/"series.json").exists():
            self.step("six teaching shots audit",["audit-series",self.tmp/"series.json"],
                      lambda v:v["ok"] and v["summary"]["frames"]==6)
            self.step("six teaching shots review",["series-review",self.tmp/"series.json"],
                      lambda v:v["admission_status"]=="delivery_admitted" and v["audit_replay"]["complete"] and not v["media_read"] and len(v["shots"])==6)
        source=r("examples/one-factor/synthetic-studio.json")
        self.step("offline A/B one variable",["create",source,"--field","camera.angle","--value",'"轻微俯拍"'],
                  lambda v:v["policy"]["delivery"] and v["budget"]["actual_generated_images"]==0 and v["variants"]["a"]["scene"]["goal"]==v["variants"]["b"]["scene"]["goal"],module="ds.compare",save="compare.json")
        self.step("compare exact replay",["verify",self.tmp/"compare.json"],lambda v:v["ok"],module="ds.compare")
        conflicting=deepcopy(source_spec)
        conflicting["goal"]="只用从画面左侧来的柔光拍摄阅读人像。"
        conflicting["fields"]["light"]=field("从画面左侧来的柔光")
        self.step("compare rejects contradictory retained goal",["create",self.put("compare-goal-conflict.json",conflicting),"--field","light","--value",'"从画面右侧来的硬光"'],
                  lambda v: not v["ok"] and "variants" not in v and ("goal" in str(v).lower() or "目标" in str(v)),module="ds.compare",code=2)
        # A duplicate JSON key is not legal input even if the final value is valid.
        bad=self.tmp/"duplicate.json";bad.write_text(json.dumps(self.read(one),ensure_ascii=False).replace('"goal":','"goal":"duplicate","goal":',1),encoding="utf-8")
        self.step("duplicate ingress rejected",["create",bad,"--field","camera.angle","--value",'"轻微俯拍"'],
                  lambda v:error_code(v,"invalid_json") and "variants" not in v,module="ds.compare",code=2)

    def run(self):
        for name,fn in (("inventories",self.inventory),("primary journey",self.core),("editing",self.editing),("catalog workflows",self.catalogs),("series and compare",self.series_compare)):
            self.group(name,fn)
        # A failed positive path must never be masked by a successful negative
        # test or by a --help invocation.
        attempted = {r["entry"] for r in self.rows if r.get("actual_exit") is not None and r.get("kind")=="positive"}
        passed = {r["entry"] for r in self.rows if r.get("passed") and r.get("kind")=="positive"}
        failed = [r for r in self.rows if not r["passed"]]
        missing=sorted(self.expected-attempted)
        unverified=sorted(self.expected-passed)
        top_attempted={k.split()[1] for k in attempted if k.startswith("ds ")}
        families={name for name,children in self.tree.items() if children}
        return {"ok":not failed and not missing and not unverified,"mode":"source" if self.source else "installed",
                "module":self.module,"top_level_registered":len(self.tree),
                "top_level_exercised":len(top_attempted),"families_registered":len(families),
                "subcommands_registered":sum(len(self.tree[f]) for f in families),
                "compare_registered":self.compare_actions,"required_leaf_entries":len(self.expected),
                "registered_leaf_entries":sorted(self.expected),"parser_inventory":self.tree,
                "positive_entries_attempted":sorted(self.expected & attempted),
                "positive_entries_passed":sorted(self.expected & passed),
                "subcommands_exercised":sum(1 for key in attempted if key.startswith("ds ") and len(key.split())==3),
                "real_positive_entries_attempted":len(self.expected & attempted),
                "real_positive_entries_passed":len(self.expected & passed),
                "missing_positive_entries":missing,"unverified_positive_entries":unverified,
                "failed_steps":failed,"steps":self.rows,"notes":self.notes,
                "actual_model_calls":0,"actual_images_generated":0,"actual_image_quality":"not_inspected",
                "generation_scope":"Only offline CLI/metadata executed; no external generation, pixel inspection or claimed visual success.",
                "coverage_basis":"Actual CLI subprocess exit and command-specific output assertions; argparse/help inventory is discovery only."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable,help="Python with installed ds wheel")
    parser.add_argument("--repo",type=Path,default=ROOT,help="fixture checkout")
    parser.add_argument("--source",action="store_true",help="explicit developer mode, never labelled installed coverage")
    parser.add_argument("--output",type=Path,help="optional JSON summary file")
    parser.add_argument("--timeout",type=int,default=120)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="ds-user-journeys-") as tmp:
        result=Matrix(str(Path(args.python).absolute()),args.repo.resolve(),Path(tmp),args.source,args.timeout).run()
    text=json.dumps(result,ensure_ascii=False,indent=2)
    if args.output:args.output.write_text(text+"\n",encoding="utf-8")
    print(text)
    return 0 if result["ok"] else 1


if __name__=="__main__":
    raise SystemExit(main())

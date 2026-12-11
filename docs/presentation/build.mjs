// Optional authoring tool: uses the bundled Codex Artifact Tool runtime.
// Set RUNTIME_NODE_MODULES, RUNTIME_PYTHON and PRESENTATION_SKILL_DIR first.
import fs from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
const root = process.cwd();
const skill = process.env.PRESENTATION_SKILL_DIR;
if (!skill || !process.env.RUNTIME_NODE_MODULES || !process.env.RUNTIME_PYTHON) {
  throw new Error('Set the three authoring runtime paths documented in README.md');
}
const load = p => import(pathToFileURL(p).href);
const { Presentation, PresentationFile } = await load(path.join(process.env.RUNTIME_NODE_MODULES, '@oai/artifact-tool/dist/artifact_tool.mjs'));
const { defineLayoutSlot, fillLayoutSlot, addSlideNumber } = await load(path.join(skill, 'container_tools/native_layout_slots.mjs'));
const { finalizePresentation, resolvePresentationFont, makeSpeakerNotesParagraphs } = await load(path.join(skill, 'container_tools/artifact_tool_utils.mjs'));
const read = async p => JSON.parse(await fs.readFile(path.join(root, p), 'utf8'));
const results = await read('artifacts/release/results.json');
const validation = await read('artifacts/validation_report.json');
const report = await read('artifacts/backtest/report.json');
const p = Presentation.create({ slideSize: { width: 1280, height: 720 } });
const font = resolvePresentationFont();
p.theme.defaultFont = font;
const C = { ink: '#124E48', text: '#253D38', muted: '#5A7066', paper: '#F4F5ED', white: '#FFFFFF', line: '#C7D4CA', accent: '#DCEA99' };
const style = (size=17, color=C.text, bold=false) => ({ typeface:font, fontSize:`${size}pt`,color,bold, insets:0, autoFit:'none',verticalAlignment:'top' });
const box = (s,name,text,x,y,w,h,size=17,color=C.text,bold=false,fill='none') => {
  const sh=s.shapes.add({name,geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill,line:{style:'solid',fill:'none',width:0}});
  sh.text=text; sh.text.style=style(size,color,bold); return sh;
};
const master=p.masters.add('QUANTECH research');
box(master,'Brand footer','QUANTECH  /  Research release',64,677,460,24,10,C.muted);
addSlideNumber(master,{position:{left:1150,top:677,width:60,height:24},style:{...style(10,C.muted),alignment:'right'}});
const bodyLayout=p.layouts.add('Research evidence'); bodyLayout.setParentLayoutId(master.id);
const titleSlot=defineLayoutSlot(bodyLayout,{name:'Title',type:'title',index:0,position:{left:64,top:45,width:1152,height:65},style:style(32,C.ink,true)});
const subtitleSlot=defineLayoutSlot(bodyLayout,{name:'Subtitle',type:'subtitle',index:1,position:{left:64,top:124,width:1152,height:67},style:style(17,C.muted)});
const notes=[];
function slide(title,subtitle,source,cues=[]){
  const s=p.slides.add(); s.setLayout(bodyLayout); s.background.fill=C.paper;
  fillLayoutSlot(s,titleSlot,title); fillLayoutSlot(s,subtitleSlot,subtitle.replace(/\.$/,''));
  box(s,'Source','Source: '+source,64,637,1152,30,10,C.muted);
  s.speakerNotes.text=makeSpeakerNotesParagraphs({cues,sources:[source]});
  notes.push({title,subtitle,source,cues}); return s;
}
function table(s, values, widths, y=220, height=330){
  const t=s.tables.add({rows:values.length,columns:values[0].length,left:64,top:y,width:1152,height,columnWidths:widths,values});
  t.borders.assign({style:'solid',fill:C.line,width:1});
  for(let r=0;r<values.length;r++){
    t.rows[r].height=height/values.length;
    for(let c=0;c<values[0].length;c++){
      const cell=t.getCell(r,c); cell.fill=r===0?C.ink:(r%2?C.white:C.paper);
      cell.text.style={...style(17,r===0?C.white:C.text,r===0),insets:14,verticalAlignment:'middle',alignment:c===0?'left':'right'};
    }
  } return t;
}
function paragraphs(s,items,x=64,y=220,w=1120,step=100){
  items.forEach((v,i)=>{box(s,'Panel heading '+i,v[0],x,y+i*step,w,34,20,C.ink,true);box(s,'Explanation '+i,v[1],x,y+40+i*step,w,60,17);});
}
// Cover uses the actual product interface, not a manufactured financial exhibit.
{
 const s=p.slides.add();s.background.fill=C.ink;
 box(s,'Title','QUANTECH',64,95,555,90,48,C.white,true);
 box(s,'Subtitle','Portfolio risk research\nfor Indian markets',64,216,540,135,28,C.white);
 box(s,'Release description','From reviewed data to explainable risk,\nportfolio scenarios and constrained allocation',64,397,540,110,17,'#D6E5DF');
 box(s,'Release date','Mehaan  /  11 December 2026',64,605,550,30,17,C.accent);
 box(s,'Product panel','',640,0,640,720,17,C.text,false,C.paper);
 const bytes=await fs.readFile(path.join(root,'docs/presentation/dashboard.png'));
 s.images.add({blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),contentType:'image/png',alt:'QUANTECH portfolio entry screen',fit:'contain',position:{left:650,top:0,width:630,height:720}});
 s.speakerNotes.text=makeSpeakerNotesParagraphs({cues:['Introduce this as a research application, with an experimental classifier and no brokerage execution.','The image is a real dashboard capture from the frozen release.'],sources:['QUANTECH repository and docs/presentation/dashboard.png, captured 11 December 2026.']});
 notes.push({title:'QUANTECH',source:'Actual dashboard screenshot, 11 December 2026'});
}
{
 const s=slide('One applied portfolio, connected analyses','Manual INR values, quantities with user marks, weights or CSV feed the same workspace.','docs/PORTFOLIO_IMPORT.md; docs/DEMO.md',['Review, then apply a canonical portfolio. Draft edits do not change applied results.','User marks are not verified market valuations. Saved strategy backtests retain their own recorded portfolio.']);
 paragraphs(s,[['Enter and review','Validate instruments, positive values, duplicate rows, dates and CSV schemas.'],['Apply and inspect','Share positions, weights and capital across risk, SHAP, allocation, liquidity and scenarios.'],['Change and reassess','Clear old results when applied holdings or governance controls change.']],64,220,1120,120);
}
{
 const s=slide('Offline evidence meets live controls','Research is built ahead of time. The serving API does not retrain or download market prices.','docs/ARCHITECTURE.md; backend/quantech; docker-compose.yml',['Explain the distinct build-time and request-time paths.','Readiness checks integrity. Live governance evaluates freshness and trust separately.']);
 const nodes=[['Reviewed inputs','Prices, calendars, turnover\nand source fingerprints'],['Research engines','Risk, ML, allocations,\nbacktests and regimes'],['Typed workspace','FastAPI contracts and\nReact portfolio analysis']];
 nodes.forEach((v,i)=>{let x=64+i*400;box(s,'Node '+i,'',x,250,350,190,17,C.text,false,C.white);box(s,'Panel heading '+i,v[0],x+22,274,308,43,22,C.ink,true);box(s,'Node detail '+i,v[1],x+22,342,308,80,17);if(i<2)box(s,'Flow '+i,'â†’',x+359,314,36,70,28,C.ink);});
 box(s,'Governance band','Governance: exposure limits, coverage, source age and model trust',64,488,1152,70,22,C.ink,true);
 box(s,'Delivery note','Compiled Nginx frontend â†’ private API â†’ frozen, fingerprinted artifacts',64,570,1152,45,17,C.muted);
}
{
 const s=slide('Coverage sets the research boundary','Historical gaps are retained. Large synthetic row counts do not create independent market episodes.','docs/MODEL_CARD.md; artifacts/classifier/metadata.json; artifacts/turnover.json',['The classifier dataset contains 300 capped synthetic portfolios over 395 feature dates.','Liquid BeES is excluded pending distribution-aware total returns. Universe selection and retrospective revisions remain limitations.']);
 table(s,[['Evidence','Frozen scope'],['Classifier universe','11 equity / gold instruments'],['Training panel','118,500 rows / 395 feature dates'],['Latest price inputs',results.prices_as_of],['Latest turnover inputs',results.turnover_as_of],['Model label maturity','2026-12-04']], [460,692],215,360);
 box(s,'Coverage caution','Turnover ends one session before prices. Governance retains that coverage warning.',64,585,1152,45,17,C.ink);
}
{
 const s=slide('Baselines challenge the tree classifier','Logistic regression leads purged validation. Persistence leads the later holdout.','artifacts/model_comparison.json; artifacts/validation_report.json; docs/MODEL_CARD.md',['These are macro F1 scores for relative forward-volatility classes, not loss predictions or trading returns.','The shipped LightGBM is an experimental integration prototype. Probabilities are uncalibrated and production approval is false.']);
 table(s,[['Model','Purged mean F1','Later holdout F1'],...results.model_comparison.map(r=>[r.model,r.macro_f1_mean.toFixed(4),validation.holdout[r.model].macro_f1.toFixed(4)])],[510,321,321],215,355);
 box(s,'Model caution','Tree SHAP explains raw model margins. It does not establish causal drivers.',64,585,1152,42,17,C.ink);
}
{
 const s=slide('Allocation remains constrained research','HRP, minimum variance and counterfactual search expose their assumptions and feasibility.','docs/ALLOCATION_AND_COUNTERFACTUALS.md; docs/GOVERNANCE.md',['HRP and minimum variance use trailing estimates and explicit caps.','Counterfactuals describe a model-scored hypothetical change, not a guaranteed future outcome.','Default Low-tier examples can be infeasible. A successful result under a changed ceiling must retain that changed assumption.']);
 paragraphs(s,[['Compare proposals','Use the same portfolio, trailing information, asset limits and sector exposure limits.'],['Test the requested change','Evaluate turnover, estimated trading costs, numerical volatility and model tier.'],['Keep failed targets visible','Report infeasibility or exhausted search budgets without silently relaxing constraints.']],64,220,1120,120);
}
{
 const s=slide('Strategy evidence spans three windows','227 daily returns across separate quality windows limit conclusions about optimizer performance.','artifacts/backtest/report.json; artifacts/release/strategy_results.csv',['Use the companion result CSV for all per-strategy metrics, costs and turnover.','Signals use prior information and execute later. Net results include configured 15 bps trading costs.','Do not concatenate gaps or claim a strategy winner. The final 25-return window is particularly short.']);
 table(s,[['Independent window','Start','End','Returns'],...report.episodes.map(e=>[e.id,e.start,e.end,String(e.observations)])],[330,290,290,242],235,260);
 box(s,'Execution detail','Past-only decisions â€¢ later execution â€¢ turnover costs â€¢ uncertainty by window'.replaceAll(' â€¢ ','   /   '),64,536,1152,75,20,C.ink);
}
{
 const l=results.portfolio_example.liquidity;
 const s=slide('Exit capacity is an estimate','Illustrative INR 1,000,000 portfolio, using real reviewed INR turnover through 8 December 2026.','contracts/liquidity.json; artifacts/turnover.json',['HDFC Bank INR 300,000, TCS INR 300,000, Reliance INR 200,000, GoldBeES INR 200,000. This is not a client account.','Capacity assumes 10% participation in 20-session median daily traded value, no volume haircut, concurrent exits and constant conditions.','One estimated session is not a guaranteed fill. Spread, market impact, circuits and settlement are omitted.']);
 table(s,[['Holding','Position INR','Daily capacity INR','Exit sessions'],...Object.entries(l.holdings).map(([k,v])=>[k,v.position_inr.toLocaleString('en-IN'),Math.round(v.daily_capacity_inr).toLocaleString('en-IN'),String(v.days_to_exit)])],[320,240,350,242],220,310);
 box(s,'Liquidity assumptions','10% participation, 20-session median, five-session horizon, unchanged conditions',64,557,1152,40,17,C.ink);
 box(s,'Liquidity limitation','Spreads, impact, circuit limits and settlement require additional inputs.',64,599,1152,32,17,C.muted);
}
{
 const st=results.portfolio_example.sector_stress;
 const s=slide('Direct sector shocks cost INR 235,000','The same illustrative portfolio loses 23.5%, leaving INR 765,000 under the selected equity shocks.','contracts/stress.json; config/scenarios.yaml',['These are imposed direct equity-price shocks, not estimated event probabilities.','Reliance is diversified. Its whole-share oil and gas mapping is a scenario simplification.','Crude-price pass-through and cross-sector spillovers are not modeled.']);
 table(s,[['Sector proxy','Applied shock','Portfolio P&L INR'],['Banking','-30%','-90,000'],['IT','-25%','-75,000'],['Oil and gas','-35%','-70,000'],['Gold','0%','0'],['Total','',st.mapped_pnl_inr.toLocaleString('en-IN')]],[500,250,402],215,365);
 box(s,'Stress limitation','Reliance uses a simplified whole-share oil and gas proxy. Spillovers are omitted.',64,591,1152,40,17,C.ink);
}
{
 const s=slide('Scenarios are conditional, not forecasts','Equal-value 11-asset mix. Simulation assumptions and replay endpoints remain explicit.','artifacts/phase8/summary.json; contracts/simulation_request.json; contracts/replay.json',['Simulation uses 2,000 paths, 20 sessions, seed 42, zero log drift, 252 trailing sessions and five-session bootstrap blocks.','COVID replay is a buy-and-hold thought experiment for the current mix at event start. The unavailable 2008 replay is not interpolated.','502 HMM-filtered points and two unavailable points are in the saved regime report. Filtering is forward-only after prior fitting.']);
 table(s,[['Analysis','Measured result'],['Gaussian terminal 95% CVaR','7.6292%'],['Block bootstrap terminal 95% CVaR','7.3797%'],['COVID current-mix replay','-32.5231%'],['2008 replay','Unavailable'],['Market regimes','Past-fitted, forward-filtered']],[735,417],215,360);
 box(s,'Simulation assumptions','20 sessions, 2,000 paths, seed 42, zero log drift, joint five-session blocks',64,592,1152,40,17,C.ink);
}
{
 const s=slide('Trust controls follow the evidence','Integrity, source freshness and production-model approval are separate checks.','docs/GOVERNANCE.md; config/governance.yaml; backend/quantech/release.py',['Advisory mode displays findings. Enforce mode blocks affected operations and constrains proposals.','Requiring a production model must block the experimental classifier.','Source age uses the actual Asia/Kolkata server date. Correct archived data will still become stale.']);
 paragraphs(s,[['Exposure and coverage','Check single-asset, sector and concentration limits and held-asset data availability.'],['Data and model trust','Display snapshot dates, source gaps, uncalibrated probabilities and baseline comparisons.'],['Traceable decisions','Return policy and evidence fingerprints with structured findings and operation eligibility.']],64,220,1120,120);
}
{
 const s=slide('Reproduce, deploy and review the limits','Phase 10 packages the demo. Production approval remains a separate research gate.','docs/REPRODUCIBILITY.md; docs/DEPLOYMENT.md; docs/PROGRESS.md',['Demonstrate python scripts/verify_release.py, then the Docker Compose production setup.','The clean-checkout historical rebuild and serving checks have different scopes. Original ingestion and initial training refresh still need reviewed source material.','Next research gates: calibration and selection, untouched final evaluation, debt total returns, calendar/universe reconciliation and liquidity impact validation.']);
 paragraphs(s,[['Reproduce','Locked dependencies, frozen evidence, integrity checks and deterministic API examples.'],['Deploy the private demo','Compiled Nginx frontend, internal API, read-only roots and integrity readiness.'],['Keep research gates open','Calibration, untouched evaluation, debt returns, historical universe and execution validation.']],64,220,1120,120);
}
const out=path.join(root,'docs/presentation'); const stage=path.join(root,'.presentation-build');
await fs.mkdir(stage,{recursive:true});await fs.mkdir(out,{recursive:true});
await fs.writeFile(path.join(out,'outline.json'),JSON.stringify(notes,null,2)+'\n');
for(const [i,s] of p.slides.items.entries()){
 const img=await p.export({slide:s,format:'png',scale:1});
 await fs.writeFile(path.join(stage,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await img.arrayBuffer()));
}
const outputName=process.env.PRESENTATION_OUTPUT || 'QUANTECH.pptx';
const candidate=path.join(stage,'candidate.pptx');await(await PresentationFile.exportPptx(p)).save(candidate);
const result=await finalizePresentation({workspaceDir:root,candidatePath:candidate,finalPath:path.join(out,outputName),pythonExecutable:process.env.RUNTIME_PYTHON,
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--cover-role','cover',...[4,5,7,8,9,10].flatMap(n=>['--require-native-table-slide',String(n)])],
 requiredNativeTableOwnerSlides:[4,5,7,8,9,10],fontPolicy:{basis:'design',families:[font]},verifyArtifactToolImport:true,receiptPath:path.join(stage,outputName+'.validation.json')});
console.log(JSON.stringify({finalPath:result.finalPath,slides:p.slides.items.length,bytes:result.byteCount}));

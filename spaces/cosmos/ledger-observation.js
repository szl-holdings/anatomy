/* Honest killinchu ledger observation for Cosmos.
 * Never treat a ledger as live without a positive success signal.
 * Empty or absent nodes with no explicit success status stay UNAVAILABLE,
 * including the legacy proxy body that returns HTTP 200 with nodes: [].
 */
const FAILURE = new Set(["UNAVAILABLE","DOWN","UNKNOWN","TIMEOUT","FAILED","FAIL","ERROR","BLOCKED","NOT_READY"]);
const SUCCESS = new Set(["OK","LIVE","SUCCESS","MEASURED","AVAILABLE","READY"]);

function token(value){
  return value==null ? "" : String(value).trim().toUpperCase();
}

export function ledgerStatusToken(body){
  if(!body || typeof body!=="object" || Array.isArray(body)) return "";
  return token(body.status ?? body.state);
}

export function hasExplicitLedgerSuccess(body){
  if(!body || typeof body!=="object" || Array.isArray(body)) return false;
  if(body.ok===true) return true;
  return SUCCESS.has(ledgerStatusToken(body));
}

export function interpretLedgerObservation({httpOk=false, httpStatus=null, body=null}={}){
  const unavailable=(detail)=> ({
    usable:false, receipts:false, nodes:null,
    label:"UNAVAILABLE · killinchu khipu ledger"+(detail?` (${detail})`:""),
  });
  if(!httpOk) return unavailable(httpStatus);
  if(!body || typeof body!=="object" || Array.isArray(body)) return unavailable();
  const status=ledgerStatusToken(body);
  if(FAILURE.has(status) || body.ok===false || body.error) return unavailable(status||"UNAVAILABLE");
  const nodes=Array.isArray(body.nodes)?body.nodes:null;
  if(!nodes || nodes.length===0){
    if(!hasExplicitLedgerSuccess(body)) return unavailable();
    return {
      usable:false, receipts:false, empty:true, nodes:[],
      label:"SEED · ledger reported 0 receipts · showing SEED",
    };
  }
  if(status && !SUCCESS.has(status)) return unavailable(status);
  return {
    usable:true, receipts:true, empty:false, nodes,
    label:"killinchu khipu ledger ("+nodes.length+" receipts · "+(body.slsa||"SLSA L1")+")",
    slsa: body.slsa||"SLSA L1",
  };
}

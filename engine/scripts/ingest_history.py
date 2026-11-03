"""Opt-in offline ingestion. No broker account or orders; no paid resources."""
import argparse, json
from midas.storage import Storage
from midas.data_catalog import INCEPTION, yahoo_history, refresh_macro


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',required=True)
    parser.add_argument('--full-macro',action='store_true')
    args=parser.parse_args()
    store=Storage()
    output={'etfs':[],'macro':[],'orders':0}
    for symbol in INCEPTION:
        key='long-history:v3:'+symbol
        try:
            result=yahoo_history(symbol,store.get_state(key))
            store.set_state(key,result)
            output['etfs'].append({k:v for k,v in result.items() if k!='bars'}|{
                'count':len(result['bars']),'first':result['bars'][0]['t'],'last':result['bars'][-1]['t']})
        except Exception as exc:
            output['etfs'].append({'symbol':symbol,'status':'unavailable','error_type':type(exc).__name__})
    for item in refresh_macro(store,full=args.full_macro,max_fetch=8 if args.full_macro else 1):
        output['macro'].append({k:v for k,v in item.items() if k!='rows'}|{'count':len(item.get('rows',[])),
             'first':(item.get('rows') or [{}])[0].get('date'),'last':(item.get('rows') or [{}])[-1].get('date')})
    with open(args.output,'w') as f:
        json.dump(output,f,indent=2)

if __name__=='__main__':main()

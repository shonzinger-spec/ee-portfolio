import csv,json,math
from inrush import Transformer
c=Transformer(); z=c.winding_base_ohm; lb=z/(2*math.pi*c.frequency_hz)
print('Zbase %.1f ohm, Lbase %.4f H' % (z,lb))
for n in ('source_l_h','leakage_l_h','magnetizing_l_sat_h','feeder_l_h_per_tap'): print('%s %g H = %.4f pu' % (n,getattr(c,n),getattr(c,n)/lb))
for n in ('source_r_ohm','winding_r_ohm','feeder_r_ohm_per_tap'): print('%s %g ohm = %.4f pu' % (n,getattr(c,n),getattr(c,n)/z))
print('rated winding current %.2f A rms, %.2f A peak' % (c.winding_rated_current_a, c.winding_rated_current_a*math.sqrt(2)))
print('transformer load R %.1f ohm, tap load R %.1f ohm' % (c.load_resistance_ohm,c.tap_load_resistance_ohm))
print('voltage bound 1.5*13800*sqrt2 = %.0f V' % (1.5*13800*math.sqrt(2)))
for d in ('demo','demo_zero_residual'):
    s=json.load(open('output/%s/summary.json'%d)); w=s['worst_case_by_peak_winding_current']
    print(d,'worst angle',w['closing_angle_deg'],'max tap peak V %.0f' % w['max_tap_peak_v'],'max core node V %.0f' % w['max_core_node_peak_v'],'pre-close peak I %.2e A' % w['pre_close_peak_current_a'])
    print(d,'first cycle peak %.1f A, cycle 6 %.1f A, cycle 21 %.1f A, last cycle %.1f A' % (w['cycle_peak_current_a'][0],w['cycle_peak_current_a'][5],w['cycle_peak_current_a'][20],w['last_cycle_peak_current_a']))
    for r in csv.DictReader(open('output/%s/tap_sag.csv'%d)):
        if r['closing_angle_deg']=='30.0' and r['phase']=='C': print(d,'phase C tap',r['tap'],'pre-close RMS %.1f V, min RMS %.1f V, post-settled RMS %.1f V, sag %.3f %%' % (float(r['pre_close_rms_v']),float(r['min_one_cycle_rms_v']),float(r['post_settled_rms_v']),float(r['sag_pct'])))

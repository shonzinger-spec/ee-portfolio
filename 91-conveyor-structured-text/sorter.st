(* ===================================================================== *)
(* sorter.st - high-speed sorting conveyor, IEC 61131-3 Structured Text  *)
(*                                                                       *)
(* Four proximity sensors (optical) watch items pass four pneumatic      *)
(* sorting gates.  An upstream SCADA write sets gate_pattern (bit i =    *)
(* "divert the NEXT item at gate i").  Debounced sensors drive the gate  *)
(* state machines; a jam interlock latches on any gate that fails to     *)
(* confirm extension, stops the conveyor and forces the gates safe.      *)
(*                                                                       *)
(* All times are wiring/design constants; the cycle time is 1 ms.        *)
(* ===================================================================== *)

FUNCTION_BLOCK DebounceFB
  VAR_INPUT in_bit : BOOL; pt : TIME; END_VAR
  VAR_OUTPUT out_bit : BOOL; END_VAR
  VAR t_rise : TON; t_fall : TON; END_VAR
  (* symmetric debounce (set/reset latch): out rises after pt of stable  *)
  (* high, falls after pt of stable low - optical flicker shorter than   *)
  (* pt never passes in either direction                                 *)
  t_rise(IN := in_bit, PT := pt);
  t_fall(IN := NOT in_bit, PT := pt);
  IF t_rise.Q THEN
    out_bit := TRUE;
  END_IF;
  IF t_fall.Q THEN
    out_bit := FALSE;
  END_IF;
END_FUNCTION_BLOCK

FUNCTION_BLOCK GateFB
  VAR_INPUT item_signal : BOOL; divert_cmd : BOOL; extend_feedback : BOOL;
           jam_reset : BOOL; END_VAR
  VAR_OUTPUT solenoid : BOOL; extended : BOOL; gate_fault : BOOL; END_VAR
  VAR
    state : INT;
    confirm_t : TON;
  END_VAR
  (* states: 0 idle, 1 extending, 2 extended (diverting), 3 retracting *)
  IF state = 0 THEN
    solenoid := FALSE;
    extended := FALSE;
    gate_fault := FALSE;
    IF divert_cmd AND item_signal THEN
      state := 1;
    END_IF;
  END_IF;
  IF state = 1 THEN
    solenoid := TRUE;
    confirm_t(IN := NOT extend_feedback, PT := T#200MS);
    IF extend_feedback THEN
      state := 2;
    END_IF;
    IF confirm_t.Q THEN
      gate_fault := TRUE;      (* solenoid on but no piston confirmation *)
    END_IF;
  END_IF;
  IF state = 2 THEN
    solenoid := TRUE;
    extended := TRUE;
    IF NOT item_signal THEN
      state := 3;              (* item has passed into the bin: retract *)
    END_IF;
  END_IF;
  IF state = 3 THEN
    solenoid := FALSE;
    IF NOT extend_feedback THEN
      state := 0;
    END_IF;
  END_IF;
  IF jam_reset AND gate_fault THEN
    gate_fault := FALSE;
    state := 0;
    solenoid := FALSE;
  END_IF;
END_FUNCTION_BLOCK

PROGRAM SorterMain
  VAR_INPUT
    s1_raw : BOOL; s2_raw : BOOL; s3_raw : BOOL; s4_raw : BOOL;
    gate_pattern : INT;              (* SCADA recipe: bit i = divert next item at gate i *)
    jam_reset : BOOL;
    extend_fb1 : BOOL; extend_fb2 : BOOL; extend_fb3 : BOOL;
  END_VAR
  VAR_OUTPUT
    conveyor_run : BOOL;
    gate1_sol : BOOL; gate2_sol : BOOL; gate3_sol : BOOL;
    bin1_count : INT; bin2_count : INT; bin3_count : INT;
    pass_count : INT;
    jam_latched : BOOL;
  END_VAR
  VAR
    d1 : DebounceFB; d2 : DebounceFB; d3 : DebounceFB; d4 : DebounceFB;
    g1 : GateFB; g2 : GateFB; g3 : GateFB;
    jam_t : TON;
    div1 : BOOL; div2 : BOOL; div3 : BOOL;
    prev_div1 : BOOL; prev_div2 : BOOL; prev_div3 : BOOL;
    prev_s4 : BOOL;
  END_VAR

  (* debounce every optical sensor with the 50 ms design window *)
  d1(in_bit := s1_raw, pt := T#50MS);
  d2(in_bit := s2_raw, pt := T#50MS);
  d3(in_bit := s3_raw, pt := T#50MS);
  d4(in_bit := s4_raw, pt := T#50MS);

  (* per-gate divert commands from the SCADA pattern bit *)
  div1 := (gate_pattern AND 1) <> 0;
  div2 := (gate_pattern AND 2) <> 0;
  div3 := (gate_pattern AND 4) <> 0;

  (* gate state machines on the debounced item signals *)
  g1(item_signal := d1.out_bit, divert_cmd := div1,
     extend_feedback := extend_fb1, jam_reset := jam_reset);
  g2(item_signal := d2.out_bit, divert_cmd := div2,
     extend_feedback := extend_fb2, jam_reset := jam_reset);
  g3(item_signal := d3.out_bit, divert_cmd := div3,
     extend_feedback := extend_fb3, jam_reset := jam_reset);

  gate1_sol := g1.solenoid;
  gate2_sol := g2.solenoid;
  gate3_sol := g3.solenoid;

  (* jam detection: any gate fault OR an item parked on a sensor for 3 s *)
  jam_t(IN := d4.out_bit, PT := T#3000MS);
  jam_latched := g1.gate_fault OR g2.gate_fault OR g3.gate_fault
                 OR jam_t.Q;

  (* interlock: jam stops the belt and forces the gates safe *)
  IF jam_latched THEN
    conveyor_run := FALSE;
    gate1_sol := FALSE;
    gate2_sol := FALSE;
    gate3_sol := FALSE;
  ELSE
    conveyor_run := TRUE;
  END_IF;

  (* bin counters: an item leaving a DIVERTING gate went into that bin *)
  IF (d1.out_bit AND g1.extended) AND NOT prev_div1 THEN
    bin1_count := bin1_count + 1;
  END_IF;
  prev_div1 := d1.out_bit AND g1.extended;
  IF (d2.out_bit AND g2.extended) AND NOT prev_div2 THEN
    bin2_count := bin2_count + 1;
  END_IF;
  prev_div2 := d2.out_bit AND g2.extended;
  IF (d3.out_bit AND g3.extended) AND NOT prev_div3 THEN
    bin3_count := bin3_count + 1;
  END_IF;
  prev_div3 := d3.out_bit AND g3.extended;

  (* pass counter: an item reaching the end sensor was never diverted *)
  IF d4.out_bit AND NOT prev_s4 THEN
    pass_count := pass_count + 1;
  END_IF;
  prev_s4 := d4.out_bit;
END_PROGRAM

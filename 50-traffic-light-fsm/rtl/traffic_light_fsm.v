`timescale 1ns/1ps
module traffic_light_fsm #(
    // All times are clock ticks. A value below one is treated as one.
    parameter integer NS_GREEN_TICKS=20,
    parameter integer EW_GREEN_TICKS=20,
    parameter integer YELLOW_TICKS=4,
    parameter integer ALL_RED_TICKS=2,
    parameter integer MIN_GREEN_TICKS=5,       // also applies before an emergency change
    parameter integer START_RED_TICKS=8,       // all red after reset, to clear the junction
    parameter integer EMERGENCY_MAX_TICKS=200, // longer than this is treated as a stuck input
    parameter integer TIMER_WIDTH=32           // must hold every tick value above
)(
    input clk, input reset,
    input emergency_ns, input emergency_ew,    // may be asynchronous
    output reg ns_red, output reg ns_yellow, output reg ns_green,
    output reg ew_red, output reg ew_yellow, output reg ew_green,
    output reg stuck_ns, output reg stuck_ew,  // request ignored until it is released
    output reg lamp_fault                      // latched; all red until reset
);
    localparam [3:0] S_NS_GREEN=0, S_NS_YELLOW=1, S_ALL_RED=2,
                     S_EW_GREEN=3, S_EW_YELLOW=4,
                     S_EM_NS_GREEN=5, S_EM_EW_GREEN=6, S_START=7;
    localparam [1:0] L_RED=0, L_YELLOW=1, L_GREEN=2;
    // Usable lengths, worked out as signed integers before they become timer values.
    localparam integer
        MIN_N    = (MIN_GREEN_TICKS < 1) ? 1 : MIN_GREEN_TICKS,
        NS_N     = (NS_GREEN_TICKS < MIN_N) ? MIN_N : NS_GREEN_TICKS,
        EW_N     = (EW_GREEN_TICKS < MIN_N) ? MIN_N : EW_GREEN_TICKS,
        YELLOW_N = (YELLOW_TICKS < 1) ? 1 : YELLOW_TICKS,
        RED_N    = (ALL_RED_TICKS < 1) ? 1 : ALL_RED_TICKS,
        START_N  = (START_RED_TICKS < 1) ? 1 : START_RED_TICKS,
        HOLD_N   = (EMERGENCY_MAX_TICKS < MIN_N) ? MIN_N : EMERGENCY_MAX_TICKS;
    // Last timer value of each interval.
    localparam [TIMER_WIDTH-1:0] MIN_LAST=MIN_N-1, NS_LAST=NS_N-1, EW_LAST=EW_N-1, YELLOW_LAST=YELLOW_N-1,
                                 RED_LAST=RED_N-1, START_LAST=START_N-1, HOLD_LAST=HOLD_N-1;

    reg [3:0] phase, phase_next;
    reg [TIMER_WIDTH-1:0] timer, timer_next;
    reg next_ns, next_ns_next;
    reg [1:0] ns_lamp, ew_lamp;
    reg [1:0] sync_ns, sync_ew;
    wire ask_ns = sync_ns[1] && !stuck_ns;
    wire ask_ew = sync_ew[1] && !stuck_ew;
    // The lamp registers must always agree with the phase that set them.
    wire mismatch = {ns_lamp, ew_lamp} != lamps(phase);

    always @* begin
        phase_next=phase;
        timer_next=(&timer) ? timer : timer+1'b1;
        next_ns_next=next_ns;
        case (phase)
            S_START: if (timer >= START_LAST) begin
                timer_next=0; phase_next=S_ALL_RED; next_ns_next=1'b1;
            end
            S_NS_GREEN: begin
                // The green already shown counts toward the minimum.
                if (ask_ns) phase_next=S_EM_NS_GREEN;
                else if (timer >= NS_LAST || (ask_ew && timer >= MIN_LAST)) begin phase_next=S_NS_YELLOW; timer_next=0; end
            end
            S_NS_YELLOW: if (timer >= YELLOW_LAST) begin
                phase_next=S_ALL_RED; timer_next=0; next_ns_next=1'b0;
            end
            S_ALL_RED: if (timer >= RED_LAST) begin
                timer_next=0;
                if (ask_ns) phase_next=S_EM_NS_GREEN;
                else if (ask_ew) phase_next=S_EM_EW_GREEN;
                else phase_next=next_ns ? S_NS_GREEN : S_EW_GREEN;
            end
            S_EW_GREEN: begin
                if (ask_ew) phase_next=S_EM_EW_GREEN;
                else if (timer >= EW_LAST || (ask_ns && timer >= MIN_LAST)) begin phase_next=S_EW_YELLOW; timer_next=0; end
            end
            S_EW_YELLOW: if (timer >= YELLOW_LAST) begin
                phase_next=S_ALL_RED; timer_next=0; next_ns_next=1'b1;
            end
            S_EM_NS_GREEN: if (!ask_ns && timer >= MIN_LAST) begin phase_next=S_NS_YELLOW; timer_next=0; end
            S_EM_EW_GREEN: if (!ask_ew && timer >= MIN_LAST) begin phase_next=S_EW_YELLOW; timer_next=0; end
            default: begin phase_next=S_START; timer_next=0; end
        endcase
        if (mismatch || lamp_fault) begin phase_next=S_START; timer_next=0; end
    end

    // Lamps for a phase: {NS, EW}.
    function [3:0] lamps(input [3:0] state);
        case (state)
            S_NS_GREEN, S_EM_NS_GREEN: lamps={L_GREEN, L_RED};
            S_NS_YELLOW: lamps={L_YELLOW, L_RED};
            S_EW_GREEN, S_EM_EW_GREEN: lamps={L_RED, L_GREEN};
            S_EW_YELLOW: lamps={L_RED, L_YELLOW};
            default: lamps={L_RED, L_RED};
        endcase
    endfunction

    always @(posedge clk) begin
        sync_ns<={sync_ns[0], emergency_ns};
        sync_ew<={sync_ew[0], emergency_ew};
        if (reset) begin
            phase<=S_START; timer<=0; next_ns<=1'b1;
            ns_lamp<=L_RED; ew_lamp<=L_RED;
            stuck_ns<=1'b0; stuck_ew<=1'b0; lamp_fault<=1'b0;
        end else begin
            phase<=phase_next; timer<=timer_next; next_ns<=next_ns_next;
            {ns_lamp, ew_lamp}<=lamps(phase_next);
            if (mismatch) lamp_fault<=1'b1;
            if (!sync_ns[1]) stuck_ns<=1'b0;
            else if (phase==S_EM_NS_GREEN && timer >= HOLD_LAST) stuck_ns<=1'b1;
            if (!sync_ew[1]) stuck_ew<=1'b0;
            else if (phase==S_EM_EW_GREEN && timer >= HOLD_LAST) stuck_ew<=1'b1;
        end
    end

    // A mismatch turns both approaches red in the same clock. Unknown codes also show red.
    always @* begin
        ns_yellow=(ns_lamp==L_YELLOW) && !mismatch; ns_green=(ns_lamp==L_GREEN) && !mismatch;
        ew_yellow=(ew_lamp==L_YELLOW) && !mismatch; ew_green=(ew_lamp==L_GREEN) && !mismatch;
        ns_red=!(ns_yellow || ns_green);
        ew_red=!(ew_yellow || ew_green);
    end
endmodule

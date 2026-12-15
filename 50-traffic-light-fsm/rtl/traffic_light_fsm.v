`timescale 1ns/1ps
module traffic_light_fsm #(
    parameter integer NS_GREEN_TICKS=20,
    parameter integer EW_GREEN_TICKS=20,
    parameter integer YELLOW_TICKS=4,
    parameter integer ALL_RED_TICKS=2
)(
    input clk, input reset,
    input emergency_ns, input emergency_ew,
    output reg ns_red, output reg ns_yellow, output reg ns_green,
    output reg ew_red, output reg ew_yellow, output reg ew_green
);
    localparam [3:0] S_NS_GREEN=0, S_NS_YELLOW=1, S_ALL_RED=2,
                     S_EW_GREEN=3, S_EW_YELLOW=4,
                     S_EM_NS_GREEN=5, S_EM_EW_GREEN=6;
    localparam [1:0] L_RED=0, L_YELLOW=1, L_GREEN=2;
    reg [3:0] phase, phase_next;
    reg [15:0] timer, timer_next;
    reg next_ns, next_ns_next;
    reg [1:0] ns_lamp, ew_lamp;
    reg [1:0] ns_lamp_next, ew_lamp_next;

    always @* begin
        phase_next=phase;
        timer_next=timer+1'b1;
        next_ns_next=next_ns;
        case (phase)
            S_NS_GREEN: begin
                if (emergency_ns) begin phase_next=S_EM_NS_GREEN; timer_next=0; end
                else if (emergency_ew || timer >= NS_GREEN_TICKS-1) begin phase_next=S_NS_YELLOW; timer_next=0; end
            end
            S_NS_YELLOW: if (timer >= YELLOW_TICKS-1) begin
                phase_next=S_ALL_RED; timer_next=0; next_ns_next=emergency_ns;
            end
            S_ALL_RED: if (timer >= ALL_RED_TICKS-1) begin
                timer_next=0;
                if (emergency_ns || (!emergency_ew && next_ns))
                    phase_next=emergency_ns ? S_EM_NS_GREEN : S_NS_GREEN;
                else phase_next=emergency_ew ? S_EM_EW_GREEN : S_EW_GREEN;
            end
            S_EW_GREEN: begin
                if (emergency_ew) begin phase_next=S_EM_EW_GREEN; timer_next=0; end
                else if (emergency_ns || timer >= EW_GREEN_TICKS-1) begin phase_next=S_EW_YELLOW; timer_next=0; end
            end
            S_EW_YELLOW: if (timer >= YELLOW_TICKS-1) begin
                phase_next=S_ALL_RED; timer_next=0; next_ns_next=emergency_ns || !emergency_ew;
            end
            S_EM_NS_GREEN: if (!emergency_ns) begin phase_next=S_NS_YELLOW; timer_next=0; end
            S_EM_EW_GREEN: if (!emergency_ew) begin phase_next=S_EW_YELLOW; timer_next=0; end
            default: begin phase_next=S_ALL_RED; timer_next=0; next_ns_next=1; end
        endcase

        ns_lamp_next=L_RED; ew_lamp_next=L_RED;
        case (phase_next)
            S_NS_GREEN, S_EM_NS_GREEN: ns_lamp_next=L_GREEN;
            S_NS_YELLOW: ns_lamp_next=L_YELLOW;
            S_EW_GREEN, S_EM_EW_GREEN: ew_lamp_next=L_GREEN;
            S_EW_YELLOW: ew_lamp_next=L_YELLOW;
            default: begin ns_lamp_next=L_RED; ew_lamp_next=L_RED; end
        endcase
    end

    always @(posedge clk) begin
        if (reset) begin
            phase<=S_NS_GREEN; timer<=0; next_ns<=0;
            ns_lamp<=L_GREEN; ew_lamp<=L_RED;
        end else begin
            phase<=phase_next; timer<=timer_next; next_ns<=next_ns_next;
            ns_lamp<=ns_lamp_next; ew_lamp<=ew_lamp_next;
        end
    end

    always @* begin
        ns_red=(ns_lamp==L_RED); ns_yellow=(ns_lamp==L_YELLOW); ns_green=(ns_lamp==L_GREEN);
        ew_red=(ew_lamp==L_RED); ew_yellow=(ew_lamp==L_YELLOW); ew_green=(ew_lamp==L_GREEN);
    end
endmodule

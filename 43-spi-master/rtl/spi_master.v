// spi_master.v - programmable SPI master controller.
// Host-programmable CPOL/CPHA and clock prescaler (div); explicit FSM
// (IDLE/RUN/FIN) drives ss_n, generates sclk (8 clocks per transfer,
// MSB first), shifts mosi out and miso in on the CPHA-correct edge.
// Synthesizable (no delays, plain regs).
`timescale 1ns/1ps
module spi_master (
    input  wire       clk,
    input  wire       rst,
    input  wire       cpol,     // idle sclk level
    input  wire       cpha,     // 0: sample on trailing edge, 1: leading edge
    input  wire [7:0] div,      // sclk half-period = (div+1) clk cycles
    input  wire [7:0] tx,
    input  wire       start,
    output reg        busy,
    output reg        done,     // 1-cycle pulse
    output reg        ss_n,
    output reg        sclk,
    output reg        mosi,
    input  wire       miso,
    output reg  [7:0] rx
);
    localparam IDLE = 0, RUN = 1, FIN = 2;
    reg [1:0] state;
    reg [7:0] tsr;              // tx shift register
    reg [7:0] rr;               // rx shift register
    reg [3:0] hc;               // half-cycle index 0..15
    reg [7:0] hcnt;
    // CPHA=0: sample on the leading (first) edge of each clock,
    //         change mosi on the trailing edge  -> even hc sample.
    // CPHA=1: change on leading, sample on trailing -> odd hc sample.
    wire sample_edge = cpha ? (hc[0] == 1) : (hc[0] == 0);

    always @(posedge clk) begin
        if (rst) begin
            state <= IDLE; busy <= 0; done <= 0;
            ss_n <= 1; sclk <= 0; mosi <= 0; rx <= 0;
            tsr <= 0; rr <= 0; hc <= 0; hcnt <= 0;
        end else begin
            done <= 0;
            case (state)
                IDLE: if (start) begin
                    tsr  <= tx;
                    rr   <= 0;
                    hc   <= 0;
                    hcnt <= div;          // load half-period
                    ss_n <= 0;
                    sclk <= cpol;         // idle level per CPOL
                    mosi <= tx[7];        // MSB first
                    busy <= 1;
                    state <= RUN;
                end
                RUN: begin
                    if (hcnt == 0) begin
                        hcnt <= div;
                        sclk <= ~sclk;
                        if (sample_edge) begin
                            rr <= {rr[6:0], miso};
                        end else if (cpha) begin
                            // CPHA=1: leading edge launches current MSB
                            mosi <= tsr[7];
                            tsr  <= {tsr[6:0], 1'b0};
                        end else begin
                            // CPHA=0: trailing edge shifts, next bit out
                            tsr  <= {tsr[6:0], 1'b0};
                            mosi <= tsr[6];
                        end
                        if (hc == 15) state <= FIN;
                        else hc <= hc + 1;
                    end else hcnt <= hcnt - 1;
                end
                FIN: begin
                    rx    <= rr;
                    done  <= 1;
                    ss_n  <= 1;
                    sclk  <= cpol;        // return to idle level
                    busy  <= 0;
                    state <= IDLE;
                end
            endcase
        end
    end
endmodule

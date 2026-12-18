// tb_spi.v - testbench for spi_master with an embedded behavioral slave
// and injected jitter.  The slave loopbacks the same byte (slave tx =
// master tx) and drives miso through a per-transfer random delay, so any
// CPHA/CPOL/shift error in the master shows up as rx != tx.  5 transfers
// cover all 4 CPOL/CPHA modes plus a second prescaler, with
// non-palindromic bytes.  Prints one RES line per transfer.
`timescale 1ns/1ps
module tb_spi ();
    reg clk = 0;
    reg rst = 1;
    reg start = 0;
    reg cpol = 0;
    reg cpha = 0;
    reg [7:0] div = 4;
    reg [7:0] tx = 0;
    wire busy, done, ss_n, sclk, mosi, miso;
    wire [7:0] rx;

    // ---- behavioral slave with jittered miso (clk-driven, mirrors the
    // master's half-cycle counter so no sclk-snoop races; miso changes
    // carry a per-transfer random delay = injected line jitter) ----
    reg s_miso = 0;
    assign miso = s_miso;
    reg [7:0] stx = 0;          // slave tx shift register
    reg [7:0] srx = 0;          // slave rx shift register
    reg [3:0] shc = 0;          // slave half-cycle index
    reg [7:0] shcnt = 0;
    reg armed = 0;
    integer jdelay = 5;         // ns of miso delay (jitter)
    always @(negedge ss_n) begin
        if (!rst) begin
            stx   = tx;
            shc   = 0;
            shcnt = div;
            armed = 1;
            if (cpha == 0) s_miso <= #(jdelay) tx[7];  // CPHA=0: bit0 at ss fall
        end
    end
    always @(posedge clk) if (armed && !ss_n) begin
        if (shcnt == 0) begin
            shcnt <= div;
            if (shc[0] == 0) begin          // leading edge
                if (cpha == 0) srx = {srx[6:0], mosi};
                else begin s_miso <= #(jdelay) stx[7]; stx = {stx[6:0], 1'b0}; end
            end else begin                  // trailing edge
                if (cpha == 1) srx = {srx[6:0], mosi};
                else begin s_miso <= #(jdelay) stx[6]; stx = {stx[6:0], 1'b0}; end
            end
            if (shc == 15) armed <= 0;
            else shc <= shc + 1;
        end else shcnt <= shcnt - 1;
    end

    spi_master dut (
        .clk(clk), .rst(rst), .cpol(cpol), .cpha(cpha), .div(div),
        .tx(tx), .start(start), .busy(busy), .done(done), .ss_n(ss_n),
        .sclk(sclk), .mosi(mosi), .miso(miso), .rx(rx)
    );

    always #5 clk = ~clk;

    integer edges = 0;                  // sclk edges while ss_n low
    integer dones = 0;                  // done pulses seen
    always @(sclk) if (!ss_n) edges = edges + 1;
    always @(negedge clk) if (done) dones = dones + 1;

    integer t, cyc, done_seen;
    reg [7:0] txb [0:4];
    initial begin
        txb[0] = 8'hA3; txb[1] = 8'h5C; txb[2] = 8'h96;
        txb[3] = 8'h3A; txb[4] = 8'hC7;
        repeat (4) @(posedge clk);
        #1 rst = 0;
        for (t = 0; t < 5; t = t + 1) begin
            @(negedge clk);
            cpol = t[0];                // mode cycles 00,01,10,11,00
            cpha = t[1];
            div  = (t == 4) ? 8'd9 : 8'd4;
            tx   = txb[t];
            jdelay = 1 + ((t * 7 + 3) % 40);   // 1..40 ns < min half-period
            start = 1;
            @(negedge clk);
            start = 0;
            edges = 0; cyc = 0; done_seen = 0;
            while (!done_seen) begin
                @(negedge clk);
                cyc = cyc + 1;
                if (done) done_seen = 1;
            end
            $display("RES TX %h RX %h SRX %h EDGES %0d CYCLES %0d IDLE %b DIV %0d",
                     tx, rx, srx, edges, cyc, sclk, div);
        end
        @(negedge clk);               // let the dones counter settle
        $display("NDONES %0d", dones);
        $display("DONE");
        $finish;
    end
endmodule

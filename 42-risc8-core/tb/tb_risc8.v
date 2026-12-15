`timescale 1ns/1ps
module tb_risc8;
    reg clk = 0;
    reg reset = 1;
    reg imem_we = 0;
    reg [7:0] imem_waddr = 0;
    reg [15:0] imem_wdata = 0;
    wire halted;
    integer i;
    risc8 dut(.clk(clk), .reset(reset), .imem_we(imem_we), .imem_waddr(imem_waddr),
              .imem_wdata(imem_wdata), .halted(halted));
    always #5 clk = ~clk;

    function [15:0] enc_imm;
        input [3:0] op; input [2:0] rd; input [2:0] rs; input integer imm;
        begin enc_imm = {op, rd, rs, imm[5:0]}; end
    endfunction
    function [15:0] enc_reg;
        input [3:0] op; input [2:0] rd; input [2:0] rs1; input [2:0] rs2;
        begin enc_reg = {op, rd, rs1, rs2, 3'b000}; end
    endfunction
    function [15:0] enc_branch;
        input [2:0] ra; input [2:0] rb; input integer offset;
        begin enc_branch = {4'h9, ra, rb, offset[5:0]}; end
    endfunction

    initial begin
        for (i = 0; i < 256; i = i + 1) begin
            dut.imem[i] = 16'h0000;
            dut.dmem[i] = 8'h00;
        end
        dut.imem[0] = enc_imm(4'h6, 3'd1, 3'd0, 5);       // r1 = 5
        dut.imem[1] = 16'h0000;
        dut.imem[2] = 16'h0000;
        dut.imem[3] = enc_imm(4'h6, 3'd2, 3'd1, -2);      // WB-to-ID bypass: r2 = r1 - 2 = 3
        dut.imem[4] = enc_reg(4'h1, 3'd3, 3'd1, 3'd2);    // r3 = 8, forwarding
        dut.imem[5] = enc_imm(4'h6, 3'd4, 3'd0, 20);      // base address
        dut.imem[6] = enc_imm(4'h8, 3'd3, 3'd4, 0);       // [r4] = r3
        dut.imem[7] = enc_imm(4'h7, 3'd5, 3'd4, 0);       // r5 = [r4]
        dut.imem[8] = enc_imm(4'h6, 3'd6, 3'd5, 1);       // load-use interlock; r6 = 9
        dut.imem[9] = enc_reg(4'h1, 3'd7, 3'd6, 3'd1);    // r7 = 14, forwarding
        dut.imem[10] = enc_branch(3'd6, 3'd3, 1);          // not taken
        dut.imem[11] = enc_branch(3'd3, 3'd3, 1);          // taken; skip PC 12
        dut.imem[12] = enc_imm(4'h8, 3'd7, 3'd4, 5);     // wrong-path store must be flushed
        dut.imem[13] = enc_reg(4'h5, 3'd7, 3'd1, 3'd2);  // XOR = 6
        dut.imem[14] = enc_imm(4'h8, 3'd7, 3'd4, 1);     // mem[21] = 6
        dut.imem[15] = enc_reg(4'h4, 3'd7, 3'd1, 3'd2);  // OR = 7
        dut.imem[16] = enc_imm(4'h8, 3'd7, 3'd4, 2);     // mem[22] = 7
        dut.imem[17] = enc_reg(4'h3, 3'd7, 3'd1, 3'd2);  // AND = 1
        dut.imem[18] = enc_imm(4'h8, 3'd7, 3'd4, 3);     // mem[23] = 1
        dut.imem[19] = enc_reg(4'h2, 3'd7, 3'd1, 3'd2);  // SUB = 2
        dut.imem[20] = enc_imm(4'h8, 3'd7, 3'd4, 4);     // mem[24] = 2
        dut.imem[21] = enc_imm(4'h6, 3'd7, 3'd0, 20);
        dut.imem[22] = enc_imm(4'h6, 3'd7, 3'd7, 22);     // r7 = 42
        dut.imem[23] = 16'hf000;

        repeat (3) @(posedge clk);
        reset <= 0;
        wait (halted);
        repeat (2) @(posedge clk);
        if (dut.regs[3] !== 8'd8) $fatal(1, "ADD/forwarding failed: r3=%0d", dut.regs[3]);
        if (dut.regs[2] !== 8'd3) $fatal(1, "WB-to-ID bypass failed: r2=%0d", dut.regs[2]);
        if (dut.regs[5] !== 8'd8) $fatal(1, "store/load failed: r5=%0d", dut.regs[5]);
        if (dut.regs[6] !== 8'd9) $fatal(1, "load-use interlock failed: r6=%0d", dut.regs[6]);
        if (dut.regs[7] !== 8'd42) $fatal(1, "branch flush/writeback failed: r7=%0d", dut.regs[7]);
        if (dut.dmem[20] !== 8'd8) $fatal(1, "store failed: mem[20]=%0d", dut.dmem[20]);
        if (dut.dmem[21] !== 8'd6 || dut.dmem[22] !== 8'd7 ||
            dut.dmem[23] !== 8'd1 || dut.dmem[24] !== 8'd2)
            $fatal(1, "XOR/OR/AND/SUB results incorrect: %0d,%0d,%0d,%0d",
                dut.dmem[21], dut.dmem[22], dut.dmem[23], dut.dmem[24]);
        if (dut.dmem[25] !== 8'd0) $fatal(1, "wrong-path store was not flushed: mem[25]=%0d", dut.dmem[25]);
        if (dut.stall_count != 1) $fatal(1, "expected one load-use stall, got %0d", dut.stall_count);
        if (dut.branch_count != 1) $fatal(1, "expected one taken branch, got %0d", dut.branch_count);
        $display("PASS: arithmetic, forwarding, memory, load-use stall, branch flush and halt");
        $finish;
    end
    initial begin #5000; $fatal(1, "timeout waiting for halt"); end
endmodule

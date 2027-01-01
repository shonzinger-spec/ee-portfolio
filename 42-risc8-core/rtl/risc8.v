`timescale 1ns/1ps
module risc8(input clk, input reset, input imem_we, input [7:0] imem_waddr,
             input [15:0] imem_wdata, output reg halted);
    reg [15:0] imem [0:255];
    reg [7:0] dmem [0:255];
    reg [7:0] regs [0:7];
    reg [7:0] pc;
    reg fetch_stopped;
    reg [31:0] stall_count, branch_count;

    reg ifid_valid;
    reg [15:0] ifid_instr;
    reg [7:0] ifid_pc;

    reg idex_valid;
    reg [3:0] idex_op;
    reg [2:0] idex_rd, idex_rs1, idex_rs2;
    reg [7:0] idex_a, idex_b, idex_pc;
    reg signed [7:0] idex_imm;
    reg idex_reg_write, idex_mem_read, idex_mem_write, idex_branch, idex_halt;

    reg exmem_valid;
    reg [2:0] exmem_rd;
    reg [7:0] exmem_result, exmem_store_data, exmem_pc;
    reg exmem_reg_write, exmem_mem_read, exmem_mem_write, exmem_halt;

    reg memwb_valid;
    reg [2:0] memwb_rd;
    reg [7:0] memwb_value;
    reg memwb_reg_write, memwb_halt;

    wire dec_uses1, dec_uses2, dec_reg_write, dec_mem_read, dec_mem_write, dec_branch, dec_halt;
    wire [2:0] dec_rs1 = ifid_instr[8:6];
    wire [2:0] dec_rs2 = ifid_instr[5:3];
    wire [2:0] dec_rd = ifid_instr[11:9];
    wire [2:0] hazard_rs1 = (ifid_instr[15:12] == 4'h9) ? dec_rd : dec_rs1;
    wire [2:0] hazard_rs2 = (ifid_instr[15:12] == 4'h9) ? dec_rs1 :
                            (ifid_instr[15:12] == 4'h8) ? dec_rd : dec_rs2;

    instruction_decoder decoder(ifid_instr, dec_uses1, dec_uses2, dec_reg_write,
        dec_mem_read, dec_mem_write, dec_branch, dec_halt);

    wire stall;
    wire [1:0] forward_a, forward_b;
    hazard_unit hazards(idex_valid && idex_mem_read, idex_rd, hazard_rs1, hazard_rs2,
        ifid_valid && dec_uses1, ifid_valid && dec_uses2,
        exmem_valid && exmem_reg_write && !exmem_mem_read, exmem_rd,
        memwb_valid && memwb_reg_write, memwb_rd, idex_rs1, idex_rs2,
        stall, forward_a, forward_b);

    wire [7:0] ex_a = (forward_a == 2'b10) ? exmem_result :
                      (forward_a == 2'b01) ? memwb_value : idex_a;
    wire [7:0] ex_b_reg = (forward_b == 2'b10) ? exmem_result :
                          (forward_b == 2'b01) ? memwb_value : idex_b;
    wire [7:0] ex_b = (idex_op == 4'h6 || idex_op == 4'h7 || idex_op == 4'h8) ? idex_imm : ex_b_reg;
    wire [7:0] dec_value_rs1 = memwb_valid && memwb_reg_write && memwb_rd != 0 && memwb_rd == hazard_rs1
                                  ? memwb_value : regs[hazard_rs1];
    wire [7:0] dec_value_rs2 = memwb_valid && memwb_reg_write && memwb_rd != 0 && memwb_rd == hazard_rs2
                                  ? memwb_value : regs[hazard_rs2];
    wire [7:0] alu_result;
    wire alu_zero;
    alu alu_unit(idex_op, ex_a, ex_b, alu_result, alu_zero);
    wire branch_taken = idex_valid && idex_branch && (ex_a == ex_b_reg);
    wire [7:0] branch_target = idex_pc + 8'd1 + idex_imm;

    always @(posedge clk) begin
        if (imem_we) imem[imem_waddr] <= imem_wdata;
    end

    integer i;
    always @(posedge clk) begin
        if (reset) begin
            pc <= 0; halted <= 0; fetch_stopped <= 0;
            stall_count <= 0; branch_count <= 0;
            ifid_valid <= 0; ifid_instr <= 16'h0000; ifid_pc <= 0;
            idex_valid <= 0; idex_op <= 0; idex_rd <= 0; idex_rs1 <= 0; idex_rs2 <= 0;
            idex_a <= 0; idex_b <= 0; idex_pc <= 0; idex_imm <= 0;
            idex_reg_write <= 0; idex_mem_read <= 0; idex_mem_write <= 0; idex_branch <= 0; idex_halt <= 0;
            exmem_valid <= 0; exmem_rd <= 0; exmem_result <= 0; exmem_store_data <= 0; exmem_pc <= 0;
            exmem_reg_write <= 0; exmem_mem_read <= 0; exmem_mem_write <= 0; exmem_halt <= 0;
            memwb_valid <= 0; memwb_rd <= 0; memwb_value <= 0; memwb_reg_write <= 0; memwb_halt <= 0;
            for (i = 0; i < 8; i = i + 1) regs[i] <= 0;
        end else begin
            if (stall) stall_count <= stall_count + 1'b1;
            if (branch_taken) branch_count <= branch_count + 1'b1;
            if (memwb_valid && memwb_reg_write && memwb_rd != 0) regs[memwb_rd] <= memwb_value;
            if (memwb_valid && memwb_halt) halted <= 1;

            memwb_valid <= exmem_valid;
            memwb_rd <= exmem_rd;
            memwb_reg_write <= exmem_reg_write;
            memwb_halt <= exmem_halt;
            if (exmem_valid && exmem_mem_read) memwb_value <= dmem[exmem_result];
            else memwb_value <= exmem_result;

            exmem_valid <= idex_valid;
            exmem_rd <= idex_rd;
            exmem_result <= alu_result;
            exmem_store_data <= ex_b_reg;
            exmem_pc <= idex_pc;
            exmem_reg_write <= idex_reg_write;
            exmem_mem_read <= idex_mem_read;
            exmem_mem_write <= idex_mem_write;
            exmem_halt <= idex_halt;
            if (exmem_valid && exmem_mem_write) dmem[exmem_result] <= exmem_store_data;

            if (branch_taken) begin
                pc <= branch_target;
                ifid_valid <= 0;
                idex_valid <= 0;
                fetch_stopped <= 0;
            end else if (stall) begin
                idex_valid <= 0;
                pc <= pc;
                ifid_valid <= ifid_valid;
            end else begin
                idex_valid <= ifid_valid;
                idex_op <= ifid_instr[15:12];
                idex_rd <= dec_rd;
                idex_rs1 <= (ifid_instr[15:12] == 4'h9) ? dec_rd : dec_rs1;
                idex_rs2 <= (ifid_instr[15:12] == 4'h9) ? dec_rs1 :
                             (ifid_instr[15:12] == 4'h8) ? dec_rd : dec_rs2;
                idex_a <= dec_uses1 ? dec_value_rs1 : 0;
                idex_b <= dec_uses2 ? dec_value_rs2 : 0;
                idex_pc <= ifid_pc;
                idex_imm <= {{2{ifid_instr[5]}}, ifid_instr[5:0]};
                idex_reg_write <= ifid_valid && dec_reg_write;
                idex_mem_read <= ifid_valid && dec_mem_read;
                idex_mem_write <= ifid_valid && dec_mem_write;
                idex_branch <= ifid_valid && dec_branch;
                idex_halt <= ifid_valid && dec_halt;

                if (ifid_valid && dec_halt) fetch_stopped <= 1;
                ifid_instr <= fetch_stopped ? 16'h0000 : imem[pc];
                ifid_pc <= pc;
                // Nothing after HALT may enter the pipeline, not even the word
                // fetched while HALT is being decoded.
                ifid_valid <= !fetch_stopped && !(ifid_valid && dec_halt);
                if (!fetch_stopped) pc <= pc + 1'b1;
            end
        end
    end
endmodule

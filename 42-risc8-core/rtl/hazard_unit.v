`timescale 1ns/1ps
module hazard_unit(
    input idex_mem_read, input [2:0] idex_rd,
    input [2:0] ifid_rs1, input [2:0] ifid_rs2,
    input ifid_uses_rs1, input ifid_uses_rs2,
    input exmem_reg_write, input [2:0] exmem_rd,
    input memwb_reg_write, input [2:0] memwb_rd,
    input [2:0] idex_rs1, input [2:0] idex_rs2,
    output stall, output reg [1:0] forward_a, output reg [1:0] forward_b
);
    assign stall = idex_mem_read && (idex_rd != 0) &&
        ((ifid_uses_rs1 && idex_rd == ifid_rs1) || (ifid_uses_rs2 && idex_rd == ifid_rs2));
    always @* begin
        forward_a = 2'b00; forward_b = 2'b00;
        if (exmem_reg_write && exmem_rd != 0 && exmem_rd == idex_rs1) forward_a = 2'b10;
        else if (memwb_reg_write && memwb_rd != 0 && memwb_rd == idex_rs1) forward_a = 2'b01;
        if (exmem_reg_write && exmem_rd != 0 && exmem_rd == idex_rs2) forward_b = 2'b10;
        else if (memwb_reg_write && memwb_rd != 0 && memwb_rd == idex_rs2) forward_b = 2'b01;
    end
endmodule

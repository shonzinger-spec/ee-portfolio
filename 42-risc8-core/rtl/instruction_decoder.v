`timescale 1ns/1ps
module instruction_decoder(
    input [15:0] instr,
    output reg uses_rs1, output reg uses_rs2,
    output reg reg_write, output reg mem_read, output reg mem_write,
    output reg branch, output reg halt
);
    wire [3:0] op = instr[15:12];
    always @* begin
        uses_rs1 = 0; uses_rs2 = 0; reg_write = 0;
        mem_read = 0; mem_write = 0; branch = 0; halt = 0;
        case (op)
            4'h1, 4'h2, 4'h3, 4'h4, 4'h5: begin
                uses_rs1 = 1; uses_rs2 = 1; reg_write = 1;
            end
            4'h6: begin uses_rs1 = 1; reg_write = 1; end
            4'h7: begin uses_rs1 = 1; reg_write = 1; mem_read = 1; end
            4'h8: begin uses_rs1 = 1; uses_rs2 = 1; mem_write = 1; end
            4'h9: begin uses_rs1 = 1; uses_rs2 = 1; branch = 1; end
            4'hf: halt = 1;
            default: begin end
        endcase
    end
endmodule

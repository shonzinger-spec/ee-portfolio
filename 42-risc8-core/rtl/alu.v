`timescale 1ns/1ps
module alu(input [3:0] op, input [7:0] a, input [7:0] b, output reg [7:0] y, output zero);
    always @* begin
        case (op)
            4'h1: y = a + b;
            4'h2: y = a - b;
            4'h3: y = a & b;
            4'h4: y = a | b;
            4'h5: y = a ^ b;
            4'h6: y = a + b;
            4'h7: y = a + b;
            4'h8: y = a + b;
            default: y = 8'h00;
        endcase
    end
    assign zero = (a == b);
endmodule

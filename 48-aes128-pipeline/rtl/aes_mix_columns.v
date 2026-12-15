`timescale 1ns/1ps
module aes_mix_columns(input [127:0] state_in, output [127:0] state_out);
    function [7:0] xtime;
        input [7:0] x;
        begin xtime = x[7] ? {x[6:0],1'b0} ^ 8'h1b : {x[6:0],1'b0}; end
    endfunction
    genvar c;
    generate for (c=0; c<4; c=c+1) begin: column
        wire [31:0] col = state_in[127-32*c -: 32];
        wire [7:0] a0=col[31:24], a1=col[23:16], a2=col[15:8], a3=col[7:0];
        wire [7:0] x0=xtime(a0), x1=xtime(a1), x2=xtime(a2), x3=xtime(a3);
        assign state_out[127-32*c -: 32] = {
            x0 ^ x1 ^ a1 ^ a2 ^ a3,
            a0 ^ x1 ^ x2 ^ a2 ^ a3,
            a0 ^ a1 ^ x2 ^ x3 ^ a3,
            x0 ^ a0 ^ a1 ^ a2 ^ x3
        };
    end endgenerate
endmodule

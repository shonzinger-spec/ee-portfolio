`timescale 1ns/1ps
module aes_sub_bytes(input [127:0] state_in, output [127:0] state_out);
    genvar i;
    generate for (i=0; i<16; i=i+1) begin: sbox_byte
        aes_sbox box_i(state_in[127-8*i -: 8], state_out[127-8*i -: 8]);
    end endgenerate
endmodule

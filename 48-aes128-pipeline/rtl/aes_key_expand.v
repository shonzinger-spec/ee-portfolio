`timescale 1ns/1ps
module aes_key_expand(input [127:0] key_in, input [7:0] rcon, output [127:0] key_out);
    wire [31:0] w0=key_in[127:96], w1=key_in[95:64], w2=key_in[63:32], w3=key_in[31:0];
    wire [31:0] rotated={w3[23:0],w3[31:24]};
    wire [31:0] subword;
    aes_sbox s0(rotated[31:24],subword[31:24]);
    aes_sbox s1(rotated[23:16],subword[23:16]);
    aes_sbox s2(rotated[15:8],subword[15:8]);
    aes_sbox s3(rotated[7:0],subword[7:0]);
    wire [31:0] n0=w0 ^ (subword ^ {rcon,24'h000000});
    wire [31:0] n1=w1 ^ n0;
    wire [31:0] n2=w2 ^ n1;
    wire [31:0] n3=w3 ^ n2;
    assign key_out={n0,n1,n2,n3};
endmodule

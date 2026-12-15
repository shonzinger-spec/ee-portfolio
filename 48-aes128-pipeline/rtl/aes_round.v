`timescale 1ns/1ps
module aes_round #(
    parameter [7:0] RCON=8'h01,
    parameter integer FINAL_ROUND=0
)(input [127:0] state_in, input [127:0] key_in,
  output [127:0] state_out, output [127:0] key_out);
    wire [127:0] sub, shifted, mixed;
    aes_sub_bytes sub_bytes(state_in,sub);
    aes_shift_rows shift_rows(sub,shifted);
    aes_mix_columns mix_columns(shifted,mixed);
    aes_key_expand key_schedule(key_in,RCON,key_out);
    assign state_out=(FINAL_ROUND ? shifted : mixed) ^ key_out;
endmodule

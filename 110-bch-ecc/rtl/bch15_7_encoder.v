`timescale 1ns/1ps
// Systematic BCH(15,7) encoder: the message, followed by the remainder of its
// division by g(x) = x^8+x^7+x^6+x^4+1. Bit i is the coefficient of x^i.
module bch15_7_encoder(
  input  wire [6:0]  message,
  output reg  [14:0] codeword
);
  reg [7:0] rest;
  reg feedback;
  integer k;
  always @* begin
    rest=8'h00;
    for(k=6;k>=0;k=k-1) begin
      feedback=rest[7]^message[k];
      rest={rest[6:0],1'b0}^(feedback?8'hD1:8'h00);
    end
    codeword={message,rest};
  end
endmodule
